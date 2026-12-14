use crate::{Channel, Error, Header, Policy};
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use std::collections::BTreeMap;

fn convert(e: Error) -> PyErr {
    match e {
        Error::Closed | Error::Poisoned => PyRuntimeError::new_err(format!("{e:?}")),
        _ => PyValueError::new_err(format!("{e:?}")),
    }
}

#[pyclass(frozen)]
struct Mailbox(Channel);

type Record<'py> = (u64, u64, u64, Bound<'py, PyBytes>);

#[pymethods]
impl Mailbox {
    #[new]
    fn new(
        policy: &str,
        capacity: usize,
        max_payload_bytes: usize,
        max_age_ns: u64,
    ) -> PyResult<Self> {
        let policy = match policy {
            "fifo" => Policy::Fifo,
            "latest" => Policy::Latest,
            _ => return Err(convert(Error::Configuration)),
        };
        Ok(Self(
            Channel::new(policy, capacity, max_payload_bytes, max_age_ns).map_err(convert)?,
        ))
    }
    fn send(
        &self,
        sequence: u64,
        acquired_ns: u64,
        available_ns: u64,
        payload: &[u8],
    ) -> PyResult<bool> {
        self.0
            .send(
                Header {
                    sequence,
                    acquired_ns,
                    available_ns,
                },
                payload,
            )
            .map_err(convert)
    }
    fn receive<'py>(&self, py: Python<'py>, now_ns: u64) -> PyResult<Option<Record<'py>>> {
        Ok(self.0.receive(now_ns).map_err(convert)?.map(|m| {
            (
                m.header.sequence,
                m.header.acquired_ns,
                m.header.available_ns,
                PyBytes::new(py, &m.payload),
            )
        }))
    }
    fn close(&self) -> PyResult<()> {
        self.0.close().map_err(convert)
    }
    fn timing(&self) -> PyResult<BTreeMap<&'static str, u64>> {
        let t = self.0.timing().map_err(convert)?;
        Ok(BTreeMap::from([
            ("delivered", t.delivered),
            ("last_age_ns", t.last_age_ns),
            ("peak_age_ns", t.peak_age_ns),
            ("last_wait_ns", t.last_wait_ns),
            ("peak_wait_ns", t.peak_wait_ns),
        ]))
    }
    fn stats(&self) -> PyResult<BTreeMap<&'static str, u64>> {
        let s = self.0.stats().map_err(convert)?;
        Ok(BTreeMap::from([
            ("accepted", s.accepted),
            ("full", s.full),
            ("delivered", s.delivered),
            ("expired", s.expired),
            ("overwritten", s.overwritten),
            ("gaps", s.gaps),
            ("queued", s.queued as u64),
            ("peak", s.peak as u64),
            ("closed", s.closed as u64),
        ]))
    }
}

#[pymodule]
fn robotics_transport(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<Mailbox>()
}
