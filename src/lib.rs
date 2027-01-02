use dc_lang_core::{Program, compile_detailed};
use pyo3::{exceptions::PyValueError, prelude::*, types::PyBytes};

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
        py.detach(|| self.evaluate(name, data).map(|v| v.to_string()))
    }

    #[pyo3(signature = (name, data, message_fields=None, callback=None))]
    fn render_json<'py>(
        &self,
        py: Python<'py>,
        name: String,
        data: String,
        message_fields: Option<String>,
        callback: Option<u8>,
    ) -> PyResult<Bound<'py, PyBytes>> {
        let bytes = py.detach(|| {
            let mut value = self.evaluate(name, data)?;
            if let Some(fields) = message_fields {
                if value["flags"] != 32768 || !value["components"].is_array() {
                    return Err(PyValueError::new_err(
                        "Expected a rendered Components V2 message",
                    ));
                }
                let fields =
                    serde_json::from_str::<serde_json::Map<String, serde_json::Value>>(&fields)
                        .map_err(|e| PyValueError::new_err(e.to_string()))?;
                value.as_object_mut().unwrap().extend(fields);
            }
            if let Some(kind) = callback {
                match kind {
                    4 if value["components"].is_array() && value["flags"].is_number() => (),
                    9 if value["title"].is_string() && value["custom_id"].is_string() => (),
                    _ => return Err(PyValueError::new_err("Wrong template kind for interaction")),
                }
                let mut envelope = serde_json::Map::new();
                envelope.insert("type".into(), kind.into());
                envelope.insert("data".into(), value);
                value = envelope.into();
            }
            serde_json::to_vec(&value).map_err(|e| PyValueError::new_err(e.to_string()))
        })?;
        Ok(PyBytes::new(py, &bytes))
    }
}

impl Compiled {
    fn evaluate(&self, name: String, data: String) -> PyResult<serde_json::Value> {
        let args: serde_json::Value =
            serde_json::from_str(&data).map_err(|e| PyValueError::new_err(e.to_string()))?;
        self.0
            .render(&name, args)
            .map_err(|e| PyValueError::new_err(e.to_string()))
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
