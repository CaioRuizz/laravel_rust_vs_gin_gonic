# Imagem de lint e testes do Rust: a slim oficial não traz rustfmt nem clippy.
FROM rust:1.99.1-slim-trixie
RUN rustup component add rustfmt clippy
