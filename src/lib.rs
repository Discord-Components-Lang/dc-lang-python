use dc_lang_core::{Program, compile_detailed};
use pyo3::{exceptions::PyValueError, prelude::*};

#[pyclass(frozen)]
struct Compiled(Program);

#[pymethods]
impl Compiled {
    #[new]
    fn new(py: Python<'_>, source: String) -> PyResult<Self> {
        py.detach(|| {
            compile_detailed(&source)
                .map(Self)
                .map_err(|e| PyValueError::new_err(serde_json::to_string(&e).unwrap()))
        })
    }

    fn render(&self, py: Python<'_>, name: String, data: String) -> PyResult<String> {
        py.detach(|| {
            let args = serde_json::from_str::<serde_json::Value>(&data)
                .map_err(|e| PyValueError::new_err(e.to_string()))?;
            self.0
                .render(&name, args)
                .map(|v| v.to_string())
                .map_err(|e| PyValueError::new_err(e.to_string()))
        })
    }
}

#[pyfunction]
fn import_json(py: Python<'_>, raw: String) -> PyResult<String> {
    py.detach(|| dc_lang_core::import_json(&raw).map_err(|e| PyValueError::new_err(e.to_string())))
}

#[pyfunction]
fn import_file(py: Python<'_>, path: std::path::PathBuf) -> PyResult<String> {
    py.detach(|| dc_lang_core::import_file(path).map_err(|e| PyValueError::new_err(e.to_string())))
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(import_json, m)?)?;
    m.add_function(wrap_pyfunction!(import_file, m)?)?;
    m.add_class::<Compiled>()
}
