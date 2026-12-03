use laravel::Application;
use laravel::foundation::ApplicationBuilder;

/// Segredo usado só nos testes.
pub const SEGREDO_JWT: &str = "segredo-de-teste";

/// Aplicação nova para os testes, com as substituições abaixo (baseado no esqueleto oficial).
pub fn create() -> Application {
    configure().create()
}

pub fn configure() -> ApplicationBuilder {
    crate::configure()
        .for_testing(env!("CARGO_MANIFEST_DIR"))
        .with_envs([
            ("APP_ENV", "testing"),
            ("APP_DEBUG", "true"),
            ("JWT_SECRET", SEGREDO_JWT),
        ])
}
