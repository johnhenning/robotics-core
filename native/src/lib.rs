//! Owned binary messages on a single in-process stream. All times are nanoseconds.
#![forbid(unsafe_code)]

#[cfg(feature = "python")]
mod bindings;
mod channel;
mod types;

pub use channel::Channel;
pub use types::{Error, Header, Message, Policy, Stats, Timing};
