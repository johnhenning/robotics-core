//! Owned binary messages on a single in-process stream. All times are nanoseconds.
#![forbid(unsafe_code)]

use std::collections::VecDeque;
use std::sync::{Mutex, MutexGuard};

#[cfg(feature = "python")]
mod bindings;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Policy {
    Fifo,
    Latest,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Configuration,
    Closed,
    InvalidStamp,
    OutOfOrder,
    Oversized,
    ClockReversed,
    Poisoned,
}

#[derive(Default, Clone, Copy, Debug)]
pub struct Stats {
    pub accepted: u64,
    pub full: u64,
    pub overwritten: u64,
    pub expired: u64,
    pub delivered: u64,
    pub gaps: u64,
    pub queued: usize,
    pub peak: usize,
    pub closed: bool,
}

/// Delivery measurements in the sender and receiver's shared clock domain.
/// A zero count distinguishes an empty snapshot from a zero-latency delivery.
#[derive(Default, Clone, Copy, Debug, PartialEq, Eq)]
pub struct Timing {
    pub delivered: u64,
    pub last_age_ns: u64,
    pub peak_age_ns: u64,
    pub last_wait_ns: u64,
    pub peak_wait_ns: u64,
}

#[derive(Clone, Copy, Debug)]
pub struct Header {
    pub sequence: u64,
    pub acquired_ns: u64,
    pub available_ns: u64,
}

#[derive(Debug)]
pub struct Message {
    pub header: Header,
    pub payload: Box<[u8]>,
}

#[derive(Default)]
struct State {
    queue: VecDeque<Message>,
    last: Option<Header>,
    now_ns: u64,
    stats: Stats,
    timing: Timing,
}

/// Single logical producer with strict sequence ordering. Share using Arc.
/// Methods serialize on a mutex but never wait for data or a free slot.
pub struct Channel {
    inner: Mutex<State>,
    policy: Policy,
    capacity: usize,
    max_payload_bytes: usize,
    max_age_ns: u64,
}

impl Channel {
    pub fn new(
        policy: Policy,
        capacity: usize,
        max_payload_bytes: usize,
        max_age_ns: u64,
    ) -> Result<Self, Error> {
        if capacity == 0
            || max_payload_bytes == 0
            || capacity.checked_mul(max_payload_bytes).is_none()
            || (policy == Policy::Latest && capacity != 1)
        {
            return Err(Error::Configuration);
        }
        let mut inner = State::default();
        inner
            .queue
            .try_reserve_exact(capacity)
            .map_err(|_| Error::Configuration)?;
        Ok(Self {
            inner: Mutex::new(inner),
            policy,
            capacity,
            max_payload_bytes,
            max_age_ns,
        })
    }
    fn lock(&self) -> Result<MutexGuard<'_, State>, Error> {
        self.inner.lock().map_err(|_| Error::Poisoned)
    }
    /// Copy accepted payloads into owned bytes. On FIFO saturation return false
    /// without advancing sequence, allowing an explicit caller-managed retry.
    pub fn send(&self, h: Header, payload: &[u8]) -> Result<bool, Error> {
        if payload.len() > self.max_payload_bytes {
            return Err(Error::Oversized);
        }
        if h.available_ns < h.acquired_ns {
            return Err(Error::InvalidStamp);
        }
        let mut s = self.lock()?;
        if s.stats.closed {
            return Err(Error::Closed);
        }
        let mut gap = 0;
        if let Some(prev) = s.last {
            if h.sequence <= prev.sequence
                || h.acquired_ns < prev.acquired_ns
                || h.available_ns < prev.available_ns
            {
                return Err(Error::OutOfOrder);
            }
            gap = h.sequence - prev.sequence - 1;
        }
        if s.queue.len() == self.capacity {
            if self.policy == Policy::Fifo {
                s.stats.full = s.stats.full.saturating_add(1);
                return Ok(false);
            }
            s.queue.pop_front();
            s.stats.overwritten += 1;
        }
        s.queue.push_back(Message {
            header: h,
            payload: payload.into(),
        });
        s.last = Some(h);
        s.stats.accepted += 1;
        s.stats.gaps += gap;
        s.stats.peak = s.stats.peak.max(s.queue.len());
        Ok(true)
    }

    /// Age limit is inclusive. A future message stays queued until available.
    pub fn receive(&self, now_ns: u64) -> Result<Option<Message>, Error> {
        let mut s = self.lock()?;
        if now_ns < s.now_ns {
            return Err(Error::ClockReversed);
        }
        s.now_ns = now_ns;
        while let Some(front) = s.queue.front() {
            if now_ns.saturating_sub(front.header.acquired_ns) > self.max_age_ns {
                s.queue.pop_front();
                s.stats.expired += 1;
            } else if now_ns >= front.header.available_ns {
                // send validates acquired <= available. Both differences are exact.
                let age = now_ns - front.header.acquired_ns;
                let wait = now_ns - front.header.available_ns;
                s.stats.delivered += 1;
                s.timing = Timing {
                    delivered: s.stats.delivered,
                    last_age_ns: age,
                    peak_age_ns: s.timing.peak_age_ns.max(age),
                    last_wait_ns: wait,
                    peak_wait_ns: s.timing.peak_wait_ns.max(wait),
                };
                return Ok(s.queue.pop_front());
            } else {
                break;
            }
        }
        Ok(None)
    }
    /// Atomically sample the last and maximum delivery age (since acquisition)
    /// and wait (since availability). Excludes dropped and pending messages.
    pub fn timing(&self) -> Result<Timing, Error> {
        Ok(self.lock()?.timing)
    }
    pub fn stats(&self) -> Result<Stats, Error> {
        let s = self.lock()?;
        Ok(Stats {
            queued: s.queue.len(),
            ..s.stats
        })
    }
    /// Refuse new data but keep queued messages available to drain.
    pub fn close(&self) -> Result<(), Error> {
        self.lock()?.stats.closed = true;
        Ok(())
    }
}
