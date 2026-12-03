use app::testing::SEGREDO_JWT;
use jsonwebtoken::{EncodingKey, Header, encode};
use laravel::testing::prelude::*;

const VALIDADE: u64 = 4_102_444_800;

fn token(segredo: &str, claims: serde_json::Value) -> String {
    let token = encode(
        &Header::default(),
        &claims,
        &EncodingKey::from_secret(segredo.as_bytes()),
    )
    .expect("token de teste");

    format!("Bearer {token}")
}

fn pedido_valido() -> serde_json::Value {
    json!({
        "cliente_email": "ana@exemplo.com",
        "itens": [{ "item_id": 1, "quantidade": 2 }, { "item_id": 5, "quantidade": 3 }],
    })
}

#[laravel::test]
async fn json_simples_responde_a_mensagem_fixa(app: Application) {
    app.get("/api/json")
        .await
        .assert_ok()
        .assert_json(json!({ "mensagem": "Olá, mundo!" }));
}

#[laravel::test]
async fn cpu_bate_com_a_referencia(app: Application) {
    // Referência calculada fora do Rust (Python, docs/contrato-api.md)...
    app.get("/api/cpu").await.assert_ok().assert_json(json!({
        "itens": 1000,
        "bytes": 113561,
        "sha256": "aeba0665db1b9aa895f070e9a79d601702f76a4ae7a30dbf4d82c47479fb5b72",
    }));
}

#[laravel::test]
async fn pedido_com_token_valido_e_criado(app: Application) {
    app.post("/api/pedidos")
        .header(
            "authorization",
            token(SEGREDO_JWT, json!({ "sub": "7", "exp": VALIDADE })),
        )
        .json(pedido_valido())
        .await
        .assert_created()
        .assert_json(json!({ "usuario": "7", "linhas": 2, "total_quantidade": 5 }));
}

#[laravel::test]
async fn pedido_sem_token_valido_e_recusado(app: Application) {
    let invalidos = [
        None,
        Some(token("outro", json!({ "sub": "7", "exp": VALIDADE }))),
        Some(token(SEGREDO_JWT, json!({ "sub": "7", "exp": 1000 }))),
        Some(token(SEGREDO_JWT, json!({ "sub": "7" }))),
        Some(token(SEGREDO_JWT, json!({ "exp": VALIDADE }))),
    ];

    for autorizacao in invalidos {
        let mut requisicao = app.post("/api/pedidos").json(pedido_valido());
        if let Some(autorizacao) = autorizacao {
            requisicao = requisicao.header("authorization", autorizacao);
        }

        requisicao
            .await
            .assert_unauthorized()
            .assert_json(json!({ "message": "Unauthenticated." }));
    }
}

#[laravel::test]
async fn pedido_invalido_e_recusado(app: Application) {
    let autorizacao = token(SEGREDO_JWT, json!({ "sub": "7", "exp": VALIDADE }));
    let invalidos = [
        json!({ "cliente_email": "ana", "itens": [{ "item_id": 1, "quantidade": 2 }] }),
        json!({ "cliente_email": "ana@exemplo.com", "itens": [] }),
        json!({ "cliente_email": "ana@exemplo.com", "itens": [{ "item_id": 1, "quantidade": 101 }] }),
        json!({ "cliente_email": "ana@exemplo.com", "itens": [{ "item_id": 0, "quantidade": 1 }] }),
        json!({ "cliente_email": "ana@exemplo.com", "itens": [{ "item_id": 1 }] }),
        json!({
            "cliente_email": "ana@exemplo.com",
            "itens": [{ "item_id": 1, "quantidade": 1 }],
            "observacao": "x".repeat(501),
        }),
    ];

    for corpo in invalidos {
        app.post("/api/pedidos")
            .header("authorization", autorizacao.clone())
            .json(corpo)
            .await
            .assert_unprocessable();
    }
}
