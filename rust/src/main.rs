use actix_web::{get, web, App, HttpServer, Responder};
use serde_json::json;

async fn factorial(n: u64) -> u64 {
    if n == 0 || n == 1 {
        return 1;
    }
    let mut result = 1;
    for i in 2..=n {
        result *= i;
    }
    result
}

#[get("/{x}")]
async fn index(x: web::Path<u64>) -> impl Responder {
    let n = x.into_inner();
    let result = factorial(n).await;
    web::Json(json!({ "result": result }))
}

#[actix_web::main]
async fn main() -> std::io::Result<()> {
    println!("Servidor rodando em http://127.0.0.1:8080");
    HttpServer::new(|| {
        App::new().service(index)
    })
    .bind(("127.0.0.1", 8080))?
    .run()
    .await
}
