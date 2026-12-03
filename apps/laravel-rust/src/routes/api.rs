use laravel::auth::Authenticate;
use laravel::prelude::*;
use serde_json::json;

use crate::http::guards::TokensJwt;
use crate::http::handlers::{cpu, itens, pedidos};

pub fn routes(route: &mut Router) {
    route.get("/json", async || Json(json!({ "mensagem": "Olá, mundo!" })));
    route.get("/cpu", cpu::show);

    route.get("/itens", itens::index);
    route.post("/itens", itens::store);
    route.get("/itens/{item}", itens::show);
    route.put("/itens/{item}", itens::update);

    route
        .middleware(Authenticate::via::<TokensJwt>())
        .group(|route| {
            route.post("/pedidos", pedidos::store);
        });
}
