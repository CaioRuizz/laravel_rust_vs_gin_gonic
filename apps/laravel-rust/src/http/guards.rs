use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode};
use laravel::auth::{Authenticatable, RequestGuard};
use laravel::hash::PasswordHash;
use laravel::prelude::*;
use serde::Deserialize;

/// Usuário vindo das claims do JWT, sem consulta ao banco (ADR 0003).
#[derive(Clone, Debug)]
pub struct Usuario {
    pub id: String,
}

impl Authenticatable for Usuario {
    type Id = String;

    fn auth_id(&self) -> String {
        self.id.clone()
    }

    fn auth_password(&self) -> Option<&PasswordHash> {
        None
    }

    fn remember_token(&self) -> Option<&str> {
        None
    }
}

pub struct TokensJwt {
    chave: DecodingKey,
    validacao: Validation,
}

impl TokensJwt {
    pub fn new(segredo: &str) -> Self {
        let mut validacao = Validation::new(Algorithm::HS256);
        validacao.set_required_spec_claims(&["exp", "sub"]);

        Self {
            chave: DecodingKey::from_secret(segredo.as_bytes()),
            validacao,
        }
    }
}

#[derive(Deserialize)]
struct Claims {
    sub: String,
}

impl RequestGuard for TokensJwt {
    type User = Usuario;

    async fn user(&self, request: &Request) -> laravel::Result<Option<Usuario>> {
        let Some(token) = request.bearer_token() else {
            return Ok(None);
        };

        Ok(decode::<Claims>(token, &self.chave, &self.validacao)
            .ok()
            .map(|dados| Usuario {
                id: dados.claims.sub,
            }))
    }
}
