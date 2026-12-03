use laravel::http::Created;
use laravel::prelude::*;
use serde::Serialize;

use crate::http::guards::Usuario;

#[laravel::input]
#[validate(authenticated)]
pub struct NovoPedido {
    #[validate(required, email, max_length(255))]
    pub cliente_email: String,
    #[validate(required, min_items(1), max_items(50))]
    pub itens: Vec<LinhaPedido>,
    #[validate(max_length(500))]
    pub observacao: Option<String>,
}

#[laravel::input]
pub struct LinhaPedido {
    #[validate(required, min_value(1))]
    pub item_id: i64,
    #[validate(required, min_value(1), max_value(100))]
    pub quantidade: i64,
}

#[derive(Serialize)]
pub struct Resumo {
    usuario: String,
    linhas: usize,
    total_quantidade: i64,
}

pub async fn store(
    Authenticated(usuario): Authenticated<Usuario>,
    Valid(pedido): Valid<NovoPedido>,
) -> Created<Resumo> {
    Created(Resumo {
        usuario: usuario.id,
        linhas: pedido.itens.len(),
        total_quantidade: pedido.itens.iter().map(|linha| linha.quantidade).sum(),
    })
}
