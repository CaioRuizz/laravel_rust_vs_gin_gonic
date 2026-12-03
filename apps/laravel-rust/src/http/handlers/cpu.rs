use laravel::prelude::*;
use serde::Serialize;
use sha2::{Digest, Sha256};

const ITENS: i64 = 1000;
const RODADAS_EXTRAS: usize = 9;

#[derive(Serialize)]
struct ItemCatalogo {
    id: i64,
    nome: String,
    categoria: String,
    preco_centavos: i64,
    estoque: i64,
    tags: [String; 3],
}

#[derive(Serialize)]
pub struct Resultado {
    itens: i64,
    bytes: usize,
    sha256: String,
}

pub async fn show() -> laravel::Result<Json<Resultado>> {
    let catalogo: Vec<ItemCatalogo> = (1..=ITENS).map(item_catalogo).collect();
    let payload = serde_json::to_vec(&catalogo)?;

    let mut hash = Sha256::digest(&payload);
    for _ in 0..RODADAS_EXTRAS {
        let mut rodada = Sha256::new();
        rodada.update(hash);
        rodada.update(&payload);
        hash = rodada.finalize();
    }

    Ok(Json(Resultado {
        itens: ITENS,
        bytes: payload.len(),
        sha256: hex::encode(hash),
    }))
}

fn item_catalogo(i: i64) -> ItemCatalogo {
    ItemCatalogo {
        id: i,
        nome: format!("item-{i:06}"),
        categoria: format!("cat-{:02}", i % 20),
        preco_centavos: (i * 7919) % 100_000,
        estoque: (i * 31) % 500,
        tags: [
            format!("t{}", i % 3),
            format!("t{}", i % 5),
            format!("t{}", i % 7),
        ],
    }
}
