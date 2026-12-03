use laravel::Application;
use laravel::foundation::ApplicationBuilder;

use crate::config::jwt::JwtConfig;
use crate::http::guards::TokensJwt;
use crate::routes;

pub fn configure() -> ApplicationBuilder {
    Application::configure()
        .with_routing(|routing, _| {
            routing.api(routes::api::routes).health("/up");
        })
        .with_services(|app| {
            app.singleton(async |app| {
                Ok(TokensJwt::new(&app.config().section::<JwtConfig>().segredo))
            });
        })
        .with_middleware(|middleware, _| {
            // Em produção só o host do APP_URL é aceito; o benchmark chama pelo nome do serviço
            // (rede do compose) e pela porta publicada no host...
            middleware.trust_hosts(["laravel-rust", "127.0.0.1", "localhost"]);
        })
}

pub fn create() -> Application {
    configure().create()
}
