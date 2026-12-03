use laravel::prelude::*;
use serde_json::json;

pub fn routes(route: &mut Router) {
    route.get("/json", async || Json(json!({ "mensagem": "Olá, mundo!" })));
}
