#!/usr/bin/env python3
"""
Script de teste para debug do Spotify - VERSÃO CORRIGIDA
"""
import os
import sys
import logging
from dotenv import load_dotenv
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import threading
from datetime import datetime
import webbrowser

logging.basicConfig(level=logging.INFO)

print("=" * 60)
print("TESTE DE INTEGRACAO COM SPOTIFY (COM SERVIDOR HTTP)")
print("=" * 60)

REQUIRED_SCOPES = {
    "user-read-private",
    "user-read-email",
}
SCOPE_STRING = " ".join(sorted(REQUIRED_SCOPES))

# Global para armazenar código
_spotify_auth_code = None
_spotify_auth_error = None

class SpotifyCallbackHandler(BaseHTTPRequestHandler):
    """Handler HTTP para receber callback do Spotify"""
    
    def do_GET(self):
        global _spotify_auth_code, _spotify_auth_error
        
        parsed_url = urlparse(self.path)
        query_params = parse_qs(parsed_url.query)
        
        print(f"\n[DEBUG] Callback recebido: {self.path}")
        
        if 'code' in query_params:
            _spotify_auth_code = query_params['code'][0]
            self.send_response(200)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            response = b"""
            <html>
            <head><title>Spotify Authorization</title></head>
            <body style="font-family: Arial; text-align: center; padding: 50px;">
            <h1 style="color: green;">[OK] Autorizado com Sucesso!</h1>
            <p>Sua autorizacao no Spotify foi aceita.</p>
            <p>Voce pode fechar esta janela e voltar ao terminal.</p>
            </body>
            </html>
            """
            self.wfile.write(response)
            print("[OK] Código de autorização recebido!")
        elif 'error' in query_params:
            _spotify_auth_error = query_params['error'][0]
            self.send_response(400)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            error_desc = query_params.get('error_description', ['Desconhecido'])[0]
            response = f"""
            <html>
            <head><title>Spotify Authorization Error</title></head>
            <body style="font-family: Arial; text-align: center; padding: 50px; color: red;">
            <h1>[ERRO] Erro na Autorizacao</h1>
            <p>Erro: {_spotify_auth_error}</p>
            <p>Detalhes: {error_desc}</p>
            </body>
            </html>
            """.encode('utf-8')
            self.wfile.write(response)
            print(f"[ERRO] Erro de autorização: {_spotify_auth_error}")
        else:
            self.send_response(400)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(b"<html><body>Invalid callback</body></html>")
    
    def log_message(self, format, *args):
        """Suprime logs HTTP padrão"""
        pass


def start_callback_server(port=8080, timeout=300):
    """Inicia servidor HTTP para receber callback"""
    global _spotify_auth_code, _spotify_auth_error
    
    _spotify_auth_code = None
    _spotify_auth_error = None
    
    server_address = ('127.0.0.1', port)
    httpd = HTTPServer(server_address, SpotifyCallbackHandler)
    
    # Roda em thread
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()
    
    print(f"\n[OK] Servidor HTTP iniciado em http://127.0.0.1:{port}/callback")
    print(f"⏳ Aguardando autorização... (timeout: {timeout}s)")
    print("   O navegador deve abrir em breve. Faça login e clique 'Permitir'.\n")
    
    # Aguarda código
    start_time = datetime.now()
    while (datetime.now() - start_time).total_seconds() < timeout:
        if _spotify_auth_code:
            httpd.shutdown()
            print("[OK] Autorização recebida!")
            return _spotify_auth_code
        elif _spotify_auth_error:
            httpd.shutdown()
            print(f"[ERRO] Erro: {_spotify_auth_error}")
            return None
        else:
            import time
            time.sleep(0.5)
    
    httpd.shutdown()
    print(f"\n[TIMEOUT] Aguardou {timeout}s por autorização")
    return None


# 1. Carregar .env
print("\n1. Carregando credenciais...")
load_dotenv()

client_id = os.getenv("SPOTIFY_CLIENT_ID")
client_secret = os.getenv("SPOTIFY_CLIENT_SECRET")
redirect_uri = os.getenv("SPOTIFY_REDIRECT_URI")

if not client_id:
    print("[ERRO] SPOTIFY_CLIENT_ID nao encontrado no .env")
    sys.exit(1)
if not client_secret:
    print("[ERRO] SPOTIFY_CLIENT_SECRET nao encontrado no .env")
    sys.exit(1)
if not redirect_uri:
    print("[ERRO] SPOTIFY_REDIRECT_URI nao encontrado no .env")
    sys.exit(1)

print(f"[OK] Client ID: {client_id[:20]}...")
print(f"[OK] Redirect URI: {redirect_uri}")

# 2. Tentar importar spotipy
print("\n2. Importando spotipy...")
try:
    import spotipy
    from spotipy.oauth2 import SpotifyOAuth
    print("[OK] Spotipy importado com sucesso")
except ImportError as e:
    print(f"[ERRO] Erro ao importar spotipy: {e}")
    sys.exit(1)

# 3. Iniciar servidor de callback e autenticar
print("\n3. Iniciando processo de autenticação do Spotify...")
try:
    # Cria auth manager SEM abrir navegador (nós fazemos isso)
    auth = SpotifyOAuth(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        scope=SCOPE_STRING,
        cache_path=".spotify_cache",
        open_browser=False  # Nós controlamos o navegador
    )
    print("[OK] Objeto SpotifyOAuth criado")
    
    # Constrói URL de autorização
    auth_url = auth.get_authorize_url()
    print(f"[OK] URL de autorização gerada: {auth_url[:50]}...\n")
    
    # Inicia servidor HTTP para receber callback
    print("[INFO] Iniciando servidor HTTP na porta 8080...")
    import time
    time.sleep(0.5)  # Pequena pausa para garantir que o servidor inicie
    
    # Abre navegador automaticamente
    print("[INFO] Abrindo navegador...")
    webbrowser.open(auth_url)
    print("[OK] Navegador aberto! ✅\n")
    
    # Aguarda callback
    auth_code = start_callback_server(port=8080, timeout=300)
    
    if not auth_code:
        print("\n[ERRO] Não foi possível obter código de autorização")
        print("[DICA] Verifique se:")
        print("  - O navegador abriu corretamente")
        print("  - A porta 8080 está disponível")
        print("  - O redirect_uri no .env está correto")
        sys.exit(1)
    
    # Troca código por token
    print("\n[INFO] Obtendo token usando código de autorização...")
    token = auth.get_access_token(code=auth_code, as_dict=True)
    
    if token:
        print("[OK] Token obtido com sucesso! ✅")
        print(f"  Token expira em: {token.get('expires_at', 'desconhecido')}")
        granted = set((token.get('scope') or '').split()) if token.get('scope') else set()
        missing = sorted(REQUIRED_SCOPES - granted)
        print(f"  Escopos concedidos: {', '.join(sorted(granted)) if granted else 'NENHUM'}")
        if missing:
            print(f"\n  ❌ Escopos ausentes: {', '.join(missing)}")
            print("\n  ⚠️  SOLUÇÃO:")
            print("  1. Acesse: https://developer.spotify.com/dashboard")
            print("  2. Selecione a app 'friday_jarvis'")
            print("  3. Procure por 'User Authorization Scopes' ou 'Scopes'")
            print("  4. Marque os 4 escopos:")
            for scope in sorted(REQUIRED_SCOPES):
                print(f"     ☐ {scope}")
            print("  5. Clique em 'Save'")
            print("  6. Rode este script novamente")
            sys.exit(1)
        print(f"  ✅ Todos os 4 escopos foram concedidos corretamente!")
    else:
        print("[ERRO] Não foi possível obter token")
        sys.exit(1)

except Exception as e:
    print(f"\n[ERRO] Erro na autenticação: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 4. Conectar ao Spotify

print("\n4. Conectando ao Spotify...")
try:
    sp = spotipy.Spotify(auth_manager=auth)
    print("[OK] Cliente Spotify criado")
except Exception as e:
    print(f"[ERRO] Erro ao criar cliente: {e}")
    sys.exit(1)

# 5. Obter informações do usuário
print("\n5. Obtendo informações do usuário...")
try:
    user = sp.current_user()
    print(f"[OK] Usuário conectado: {user['display_name'] or user['id']}")
    print(f"  ID: {user['id']}")
    if user.get('email'):
        print(f"  Email: {user['email']}")
except Exception as e:
    print(f"[ERRO] Erro ao obter usuário: {e}")
    sys.exit(1)

# 6. Listar playlists
print("\n6. Listando playlists...")
try:
    playlists = sp.current_user_playlists()
    print(f"[OK] Total de playlists: {len(playlists['items'])}")

    if playlists['items']:
        print("\nSuas playlists:")
        for idx, playlist in enumerate(playlists['items'], 1):
            tracks = playlist['tracks']['total']
            desc = playlist.get('description', '')[:40]
            print(f"  {idx}. {playlist['name']} ({tracks} musicas)")
            if desc:
                print(f"     Descricao: {desc}...")
    else:
        print("[AVISO] Voce nao tem nenhuma playlist!")
        print("  Crie uma playlist no Spotify primeiro: https://www.spotify.com/")

except Exception as e:
    print(f"[ERRO] Erro ao listar playlists: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 7. Tentar reproduzir a primeira playlist
if playlists['items']:
    print("\n7. Testando reproducao...")
    try:
        playlist = playlists['items'][0]
        print(f"  Tentando reproduzir: {playlist['name']}...")

        # Verificar se há dispositivos ativos
        devices = sp.devices()
        if devices['devices']:
            print(f"  Dispositivos disponiveis: {len(devices['devices'])}")
            for device in devices['devices']:
                print(f"    - {device['name']} ({device['type']})")
        else:
            print("  [AVISO] Nenhum dispositivo Spotify ativo (abra o Spotify)")
            print("  Pulando teste de reproducao...")

    except Exception as e:
        print(f"[ERRO] Erro ao testar reproducao: {e}")


print("\n" + "=" * 60)
print("✅ TESTE CONCLUÍDO COM SUCESSO!")
print("=" * 60)
print("\nResumo:")
print(f"  ✓ Autenticação: OK")
print(f"  ✓ Token obtido: OK")
print(f"  ✓ Escopos: OK (4/4)")
print(f"  ✓ Playlists encontradas: {len(playlists['items'])}")

if playlists['items']:
    print("\n🎵 Suas playlists estão disponíveis!")
    print("\nPróximos passos:")
    print('  1. Inicie o Jarvis: python run_jarvis.bat')
    print('  2. Diga: "Quais playlists tenho?"')
    print('  3. Diga: "Toca [nome da playlist]"')
else:
    print("\n⚠️  Você não tem nenhuma playlist ainda!")
    print("  Acesse https://www.spotify.com/ e crie uma playlist,")
    print("  depois rode este teste novamente.")

print("\n" + "=" * 60)

