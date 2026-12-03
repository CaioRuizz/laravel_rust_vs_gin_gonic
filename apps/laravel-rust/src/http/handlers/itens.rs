use laravel::http::Created;
use laravel::model::{create, update};
use laravel::prelude::*;
use serde_json::{Value, json};

use crate::models::Item;

#[laravel::input(fills = Item)]
#[validate(anyone)]
pub struct DadosItem {
    #[validate(required, max_length(255))]
    pub nome: String,
    #[validate(required, max_length(50))]
    pub categoria: String,
    #[validate(required, min_value(0))]
    pub preco_centavos: i64,
    #[validate(required, min_value(0))]
    pub estoque: i32,
}

#[laravel::query]
pub struct FiltroItens {
    pub categoria: String,
    #[default = 20]
    #[validate(min_value(1), max_value(100))]
    pub limite: u64,
}

pub async fn index(Query(filtro): Query<FiltroItens>) -> laravel::Result<Json<Value>> {
    let itens = Item::query()
        .filter(Item::categoria.eq(&filtro.categoria))
        .order_by(Item::id)
        .limit(filtro.limite)
        .get()
        .await?;

    Ok(Json(json!({ "dados": itens })))
}

pub async fn show(item: Item) -> Json<Item> {
    Json(item)
}

pub async fn store(Valid(dados): Valid<DadosItem>) -> laravel::Result<Created<Item>> {
    let item = create!(Item { ..dados }).await?;

    Ok(Created(item))
}

pub async fn update(mut item: Item, Valid(dados): Valid<DadosItem>) -> laravel::Result<Json<Item>> {
    update!(item { ..dados }).await?;

    Ok(Json(item))
}
