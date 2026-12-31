"""End-to-end browser coverage for the InvestAI user journeys."""
import os
import uuid
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

BASE_URL = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:5173")
IS_HTTPS = urlparse(BASE_URL).scheme == "https"
REFRESH_COOKIE_NAME = "__Secure-investai_refresh" if IS_HTTPS else "investai_refresh"
PASSWORD = "E2E-Strong-Password-2026!"


def email(label: str) -> str:
    return f"{label}-{uuid.uuid4().hex[:12]}@example.com"


def main() -> None:
    first_email = "e2e-primary@investai.test"
    second_email = "e2e-secondary@investai.test"
    pending_email = email("pending")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(ignore_https_errors=IS_HTTPS)
        page = context.new_page()
        page.set_default_timeout(15_000)

        page.goto(BASE_URL, wait_until="networkidle")
        expect(page.get_by_role("heading", name="Acesse o InvestAI")).to_be_visible()
        assert page.evaluate("window.isSecureContext") is IS_HTTPS
        page.get_by_role("button", name="Ainda não tem conta? Criar conta").click()
        page.get_by_label("Nome de exibição").fill("Conta Pendente E2E")
        page.get_by_label("E-mail").fill(pending_email)
        page.get_by_label("Senha").fill(PASSWORD)
        page.get_by_role("button", name="Criar conta").click()
        expect(page.get_by_text("Se a solicitação puder ser processada, você receberá instruções no e-mail informado.")).to_be_visible()
        expect(page.get_by_role("heading", name="Acesse o InvestAI")).to_be_visible()

        page.get_by_label("E-mail").fill(first_email)
        page.get_by_label("Senha").fill(PASSWORD)
        page.get_by_role("button", name="Entrar").click()
        expect(page.get_by_role("heading", name="Seu panorama financeiro")).to_be_visible()

        # Refresh credentials are HttpOnly cookies, never browser storage.
        assert page.evaluate("sessionStorage.getItem('investai.refresh_token')") is None
        assert page.evaluate("localStorage.getItem('investai.refresh_token')") is None
        document_cookies = page.evaluate("document.cookie")
        assert "investai_csrf=" in document_cookies
        assert REFRESH_COOKIE_NAME not in document_cookies
        auth_cookies = context.cookies()
        refresh_cookie = next(cookie for cookie in auth_cookies if cookie["name"] == REFRESH_COOKIE_NAME)
        csrf_cookie = next(cookie for cookie in auth_cookies if cookie["name"] == "investai_csrf")
        assert refresh_cookie["httpOnly"] is True
        assert refresh_cookie["secure"] is IS_HTTPS
        assert csrf_cookie["secure"] is IS_HTTPS
        assert refresh_cookie["sameSite"] == "Lax"
        assert csrf_cookie["sameSite"] == "Lax"
        assert refresh_cookie["path"] == "/api/v1/auth"

        # The refresh endpoint rejects an untrusted Origin even with valid session cookies.
        rejected = page.request.post(
            f"{BASE_URL}/api/v1/auth/refresh",
            headers={"Origin": "https://untrusted.example",
                     "X-CSRF-Token": csrf_cookie["value"]},
        )
        assert rejected.status == 403

        page.get_by_role("button", name="Minhas carteiras").click()
        page.get_by_role("button", name="Nova carteira").click()
        page.get_by_label("Nome da carteira").fill("Carteira privada E2E")
        page.get_by_label("Descrição (opcional)").fill("Não deve aparecer para outra conta.")
        page.get_by_role("button", name="Salvar carteira").click()
        expect(page.get_by_role("heading", name="Carteira privada E2E")).to_be_visible()

        page.get_by_role("button", name="Nova operação").click()
        page.get_by_label("Ativo").select_option(label="E2E01 · Ativo de teste E2E")
        page.get_by_label("Tipo").select_option("BUY")
        page.get_by_label("Quantidade").fill("5")
        page.get_by_label("Preço unitário").fill("10")
        page.get_by_role("button", name="Registrar operação").click()
        expect(page.get_by_text("Operação simulada registrada.")).to_be_visible()
        expect(page.get_by_text("Compra", exact=True)).to_be_visible()

        page.get_by_role("button", name="Nova operação").click()
        page.get_by_label("Ativo").select_option(label="E2E01 · Ativo de teste E2E")
        page.get_by_label("Tipo").select_option("SELL")
        page.get_by_label("Quantidade").fill("2")
        page.get_by_label("Preço unitário").fill("12")
        page.get_by_role("button", name="Registrar operação").click()
        expect(page.get_by_text("Operação simulada registrada.")).to_be_visible()
        expect(page.get_by_text("Venda", exact=True)).to_be_visible()
        expect(page.locator(".portfolio-detail table").first).to_contain_text("3")

        page.get_by_role("button", name="Watchlist").click()
        page.get_by_label("Adicionar ativo").select_option(label="E2E01 · Ativo de teste E2E")
        expect(page.get_by_text("E2E01", exact=True)).to_be_visible()
        page.get_by_role("button", name="Remover E2E01").click()
        expect(page.get_by_text("E2E01", exact=True)).to_have_count(0)
        page.get_by_label("Adicionar ativo").select_option(label="E2E01 · Ativo de teste E2E")
        expect(page.get_by_text("E2E01", exact=True)).to_be_visible()

        # Reload must perform a successful refresh over the same HTTPS origin.
        refresh_responses = []
        page.on("response", lambda response: refresh_responses.append(response.status)
                if response.url.endswith("/api/v1/auth/refresh") else None)
        page.reload(wait_until="networkidle")
        expect(page.get_by_role("heading", name="Seu panorama financeiro")).to_be_visible()
        assert 200 in refresh_responses, f"Refresh did not succeed: {refresh_responses}"
        assert page.evaluate("sessionStorage.getItem('investai.refresh_token')") is None
        assert page.evaluate("localStorage.getItem('investai.refresh_token')") is None
        expect(page.get_by_text("Conta Primária E2E")).to_be_visible()

        page.get_by_role("button", name="Sair").click()
        expect(page.get_by_role("heading", name="Acesse o InvestAI")).to_be_visible()

        page.get_by_label("E-mail").fill(first_email)
        page.get_by_label("Senha").fill(PASSWORD)
        page.get_by_role("button", name="Entrar").click()
        expect(page.get_by_role("heading", name="Seu panorama financeiro")).to_be_visible()
        page.get_by_role("button", name="Sair").click()
        expect(page.get_by_role("heading", name="Acesse o InvestAI")).to_be_visible()

        page.get_by_label("E-mail").fill(second_email)
        page.get_by_label("Senha").fill(PASSWORD)
        page.get_by_role("button", name="Entrar").click()
        expect(page.get_by_role("heading", name="Seu panorama financeiro")).to_be_visible()
        page.get_by_role("button", name="Minhas carteiras").click()
        expect(page.get_by_text("Carteira privada E2E")).to_have_count(0)
        expect(page.get_by_text("Você ainda não criou uma carteira.")).to_be_visible()
        page.get_by_role("button", name="Watchlist").click()
        expect(page.get_by_text("E2E01", exact=True)).to_have_count(0)

        page.get_by_role("button", name="Sair").click()
        expect(page.get_by_role("heading", name="Acesse o InvestAI")).to_be_visible()
        browser.close()


if __name__ == "__main__":
    main()
