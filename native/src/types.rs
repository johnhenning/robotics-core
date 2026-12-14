//! Channel policies, wire metadata, owned messages and telemetry snapshots.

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
