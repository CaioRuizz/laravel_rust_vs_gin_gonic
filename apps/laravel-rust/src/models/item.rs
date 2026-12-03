use laravel::model::model;

#[model(table = "itens")]
pub struct Item {
    pub id: i64,
    pub nome: String,
    pub categoria: String,
    pub preco_centavos: i64,
    pub estoque: i32,
}
