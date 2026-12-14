use robotics_transport::{Channel, Error, Header, Policy};
use std::{sync::Arc, thread};

fn stamp(n: u64) -> Header {
    Header {
        sequence: n,
        acquired_ns: n,
        available_ns: n,
    }
}

#[test]
fn saturation_preserves_owned_fifo_and_retry() {
    let q = Channel::new(Policy::Fifo, 1, 5, 100).unwrap();
    let mut data = [1u8, 2, 3];
    assert!(q.send(stamp(0), &data).unwrap());
    data[0] = 4;
    assert!(!q.send(stamp(1), &data).unwrap());
    assert_eq!(&*q.receive(0).unwrap().unwrap().payload, &[1, 2, 3]);
    assert!(q.send(stamp(1), &data).unwrap());
    assert_eq!(&*q.receive(1).unwrap().unwrap().payload, &[4, 2, 3]);
    let stats = q.stats().unwrap();
    assert_eq!(
        (stats.accepted, stats.delivered, stats.full, stats.gaps),
        (2, 2, 1, 0)
    );
}

#[test]
fn clock_and_loss() {
    let q = Channel::new(Policy::Latest, 1, 4, 3).unwrap();
    q.send(stamp(0), b"x").unwrap();
    q.send(stamp(2), b"y").unwrap();
    assert_eq!(q.send(stamp(2), b"z"), Err(Error::OutOfOrder));
    assert_eq!(q.send(stamp(3), b"large"), Err(Error::Oversized));
    assert!(q.receive(1).unwrap().is_none());
    assert!(matches!(q.receive(0), Err(Error::ClockReversed)));
    assert!(q.receive(6).unwrap().is_none());
    q.close().unwrap();
    assert_eq!(q.send(stamp(3), b""), Err(Error::Closed));
    let stats = q.stats().unwrap();
    assert_eq!(
        (stats.expired, stats.overwritten, stats.gaps, stats.peak),
        (1, 1, 1, 1)
    );
}

#[test]
fn concurrent_delivery() {
    let q = Arc::new(Channel::new(Policy::Fifo, 16, 8, u64::MAX).unwrap());
    let tx = q.clone();
    let producer = thread::spawn(move || {
        for i in 0u64..10_000 {
            while !tx.send(stamp(i), &i.to_le_bytes()).unwrap() {
                thread::yield_now();
            }
        }
        tx.close().unwrap();
    });
    let mut seq = 0u64;
    loop {
        if let Some(m) = q.receive(u64::MAX).unwrap() {
            assert_eq!(m.header.sequence, seq);
            assert_eq!(&*m.payload, &seq.to_le_bytes());
            seq += 1;
        } else {
            let state = q.stats().unwrap();
            if state.closed && state.queued == 0 {
                break;
            }
            thread::yield_now();
        }
    }
    producer.join().unwrap();
    assert_eq!(seq, 10_000);
    assert!(q.stats().unwrap().peak <= 16);
}

#[test]
fn delivery_age_and_wait_have_independent_peaks() {
    let q = Channel::new(Policy::Fifo, 2, 8, 10).unwrap();
    q.send(
        Header {
            available_ns: 10,
            ..stamp(1)
        },
        b"first",
    )
    .unwrap();
    q.send(stamp(10), b"second").unwrap();
    assert!(q.receive(9).unwrap().is_none());
    assert_eq!(q.timing().unwrap(), Default::default());
    q.close().unwrap();
    assert!(q.receive(11).unwrap().is_some());
    let t = q.timing().unwrap();
    assert_eq!((t.delivered, t.last_age_ns, t.last_wait_ns), (1, 10, 1));
    assert!(q.receive(16).unwrap().is_some());
    let t = q.timing().unwrap();
    assert_eq!((t.delivered, t.last_age_ns, t.last_wait_ns), (2, 6, 6));
    assert_eq!((t.peak_age_ns, t.peak_wait_ns), (10, 6));
    assert!(matches!(q.receive(15), Err(Error::ClockReversed)));
    assert!(q.receive(40).unwrap().is_none());
    assert_eq!(q.timing().unwrap(), t);
}

#[test]
fn excluded_messages_and_unsigned_boundaries() {
    let q = Channel::new(Policy::Latest, 1, 8, 5).unwrap();
    q.send(stamp(0), b"old").unwrap();
    q.send(stamp(1), b"expired").unwrap();
    assert!(q.receive(7).unwrap().is_none());
    assert_eq!(q.timing().unwrap(), Default::default());
    q.send(stamp(u64::MAX), b"last").unwrap();
    assert!(q.receive(u64::MAX).unwrap().is_some());
    let t = q.timing().unwrap();
    assert_eq!((t.delivered, t.peak_age_ns, t.peak_wait_ns), (1, 0, 0));
}

#[test]
fn delivery_count_excludes_expired_and_pending_messages() {
    let q = Channel::new(Policy::Fifo, 3, 8, 1).unwrap();
    for i in [0, 3, 5] {
        q.send(stamp(i), b"x").unwrap();
    }
    for (now, delivered) in [(2, 0), (3, 1), (4, 1), (5, 2)] {
        q.receive(now).unwrap();
        assert_eq!(q.stats().unwrap().delivered, delivered);
        assert_eq!(q.timing().unwrap().delivered, delivered);
    }
    assert_eq!(q.stats().unwrap().expired, 1);
}
