use dc_lang_core::{Program, compile_detailed};
use pyo3::{exceptions::PyValueError, prelude::*};

#[pyclass(frozen)]
struct Compiled(Program, dc_lang_core::Sources);

#[pymethods]
impl Compiled {
    #[new]
    fn new(py: Python<'_>, source: String) -> PyResult<Self> {
        py.detach(|| {
            compile_detailed(&source)
                .map(|p| Self(p, Default::default()))
                .map_err(|e| PyValueError::new_err(serde_json::to_string(&e).unwrap()))
        })
    }

    #[staticmethod]
    fn project(
        py: Python<'_>,
        entry: String,
        files: std::collections::HashMap<String, String>,
    ) -> PyResult<Self> {
        py.detach(|| {
            dc_lang_core::compile_project(&entry, &files)
                .map(|p| Self(p, Default::default()))
                .map_err(|e| PyValueError::new_err(serde_json::to_string(&e).unwrap()))
        })
    }

    #[staticmethod]
    fn load(
        py: Python<'_>,
        root: std::path::PathBuf,
        entry: String,
        previous: Option<&Self>,
    ) -> PyResult<Option<Self>> {
        py.detach(|| {
            if previous.is_some_and(|p| p.1.unchanged(&root)) {
                return Ok(None);
            }
            dc_lang_core::Sources::load(&root, &entry)
                .map(|(sources, p)| Some(Self(p, sources)))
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
