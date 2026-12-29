# 🔐 Como Habilitar Escopos do Spotify - Passo a Passo

## Problema
Sua aplicação Spotify não tem permissão para acessar playlists.

Erro: `"Insufficient client scope"`

## Solução

### **Passo 1: Acesse o Spotify Developer Dashboard**
```
URL: https://developer.spotify.com/dashboard/applications
```

### **Passo 2: Faça login com sua conta Spotify**
- Se não tiver conta, crie uma em https://www.spotify.com/

### **Passo 3: Selecione sua aplicação**
- Procure por "friday_jarvis" ou use o ID:
  ```
  SEU_CLIENT_ID
  ```

### **Passo 4: Clique em "Edit Settings"**
![screenshot: clique no botão Edit Settings]

### **Passo 5: Verificar Redirect URIs**
Na seção "Redirect URIs", adicione se não tiver:
```
http://127.0.0.1:8888/callback
```

Depois clique em "Add"

### **Passo 6: Habilitar Escopos (IMPORTANTE!)**
Procure por "Requested User Authorization Scopes" ou similar

Marque as seguintes opções:
- ☐ `user-read-private` - Ler informações privadas
- ☐ `playlist-read-private` - Ler playlists privadas
- ☐ `playlist-read-public` - Ler playlists públicas
- ☐ `user-modify-playback-state` - Controlar reprodução

Deve ficar assim (com ✓):
```
[✓] user-read-private
[✓] user-read-email
[✓] playlist-read-private
[✓] playlist-read-public
[✓] user-modify-playback-state
[✓] user-read-playback-state
```

### **Passo 7: Salvar**
Clique em "Save" ou "Update"

### **Passo 8: Limpar Cache**
No terminal, execute:
```bash
cd "C:\Users\Usuario\Desktop\Programação\friday_jarvis"
rm -f .cache
```

### **Passo 9: Testar**
```bash
./venv/Scripts/python test_spotify.py
```

Deve aparecer:
```
[OK] Usuario conectado: Seu Nome
[OK] Total de playlists: X
```

---

## Se Ainda Não Funcionar

1. **Feche e reabra o terminal**
2. **Limpe o cache novamente:** `rm -f .cache`
3. **Tente de novo:** `./venv/Scripts/python test_spotify.py`

Se abrir uma janela do navegador pedindo para autorizar, clique em "Autorizar"

---

## Checklist Final

- [x] Acessei https://developer.spotify.com/dashboard
- [x] Selecionei minha app
- [x] Cliquei em "Edit Settings"
- [x] Confirmei Redirect URI: http://127.0.0.1:8888/callback
- [x] Marque todos os escopos necessários
- [x] Cliquei em Save
- [x] Limpei o cache (.cache)
- [x] Testei com test_spotify.py

---

## Screenshots de Referência

### Localizando a aplicação:
```
Dashboard
└── Applications
    └── friday_jarvis (SEU_CLIENT_ID)
```

### Botão Edit Settings:
Deve estar no topo da página da aplicação

### Seção de Escopos:
Procure por "Requested User Authorization Scopes"
Pode estar num formulário abaixo das URLs

---

## Depois de Habilitar

Você poderá usar no Jarvis:

```
Você: "Qual playlists tenho?"
Jarvis: "Your Spotify playlists:
📌 Trabalho (42 tracks)
📌 Academia (67 tracks)
..."

Você: "Toca Trabalho"
Jarvis: "Now playing playlist: Trabalho, sir."

Você: "Mostra as musicas de Academia"
Jarvis: "Tracks from 'Academia':
🎵 Pump It Up...
🎵 Can't Stop...
"
```

---

## Suporte

Se der erro "invalid_scope":
1. Verifique se os escopos estão marcados na dashboard
2. Limpe o cache: `rm -f .cache`
3. Tente novamente

Se der erro "Insufficient client scope":
1. Mesmo procedimento acima
2. Aguarde 5 minutos após salvar na dashboard
3. Tente novamente

Se der erro de autenticação:
1. Certifique-se que os credenciais estão corretos em `.env`
2. Clique em "Autorizar" quando o navegador pedir
3. Pronto!
