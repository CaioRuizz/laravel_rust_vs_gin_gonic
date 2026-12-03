use laravel::testing::prelude::*;

#[laravel::test]
async fn json_simples_responde_a_mensagem_fixa(app: Application) {
    app.get("/api/json")
        .await
        .assert_ok()
        .assert_json(json!({ "mensagem": "Olá, mundo!" }));
}
