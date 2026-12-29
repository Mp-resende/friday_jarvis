# 🎵 Guia Completo - Spotify Playlists com Jarvis

## ✨ Novos Recursos Adicionados

### 1. **Listar Minhas Playlists**
```
Você: "Qual playlists tenho no Spotify?"
Você: "Mostra minhas playlists"
Você: "Liste minhas playlists"

Jarvis: (executa list_my_playlists())
Resultado:
📌 Relaxing Music (45 tracks) - Calming sounds for focus...
📌 Rock Classics (89 tracks) - Best rock hits of all time...
📌 Working Out (34 tracks) - High energy tracks...
```

---

### 2. **Reproduzir uma Playlist**
```
Você: "Toca minha playlist de rock"
Você: "Reproduz a playlist 'Relaxing Music'"
Você: "Vira aquela playlist de workout"

Jarvis: (executa play_playlist("rock"))
Resultado: "Now playing playlist: Rock Classics, sir."
```

---

### 3. **Ver Músicas de uma Playlist**
```
Você: "Qual é as músicas da minha playlist relaxing?"
Você: "Mostra as músicas de 'Rock Classics'"
Você: "Quais são as primeiras 15 musicas de 'Workout'?"

Jarvis: (executa get_playlist_tracks("relaxing", limit=10))
Resultado:
Tracks from 'Relaxing Music':
🎵 Weightless by Marconi Union (8m)
🎵 Peaceful Piano by Yiruma (5m)
🎵 Ocean Sounds by Ambient Music (12m)
```

---

## 🔑 Permissões Necessárias

O Jarvis agora tem acesso a:
- ✅ `playlist-read-private` - Suas playlists privadas
- ✅ `playlist-read-public` - Suas playlists públicas  
- ✅ `user-library-read` - Sua biblioteca
- ✅ `user-modify-playback-state` - Controlar playback
- ✅ `user-read-playback-state` - Ler estado do playback

**Primeira vez:** Quando usar um desses recursos, o Spotify pedirá permissão. Clique em "Permitir".

---

## 💬 Exemplos de Conversas

### **Exemplo 1: Descobrir Playlists**
```
Você: "Quais são minhas playlists?"
Jarvis: "Você tem 5 playlists:
📌 Trabalho (42 tracks)
📌 Academia (67 tracks)
📌 Relaxamento (28 tracks)
📌 Festa (89 tracks)
📌 Clássicos (15 tracks)"

Você: "Que músicas tem na playlist 'Relaxamento'?"
Jarvis: "Tracks from 'Relaxamento':
🎵 Weightless by Marconi Union
🎵 Peaceful Piano by Yiruma
🎵 Moonlight by Debussy
🎵 Clair de Lune by Franz Liszt"
```

### **Exemplo 2: Reproduzir Durante o Dia**
```
Você: "Toca a playlist de trabalho"
Jarvis: "Now playing playlist: Trabalho, sir."

[Depois]
Você: "Muda para Academia"
Jarvis: "Now playing playlist: Academia, sir."

[Depois]
Você: "Pausa"
Jarvis: "Music paused, sir."

Você: "Volta a playlist de relaxamento"
Jarvis: "Now playing playlist: Relaxamento, sir."
```

### **Exemplo 3: Procurar Música Específica**
```
Você: "Tem alguma música de The Beatles na minha playlist de clássicos?"
Jarvis: get_playlist_tracks("clássicos")
"Aqui estão as músicas:
🎵 Hey Jude by The Beatles
🎵 Yesterday by The Beatles
🎵 Imagine by John Lennon"

Você: "Toca 'Hey Jude'"
Jarvis: "Procurando na Spotify..."
```

---

## 📋 Referência de Tools

### **list_my_playlists()**
```
Função: Listra todas suas playlists
Entrada: Nenhuma
Saída: Nome, número de faixas, descrição de cada playlist

Uso:
Você: "Qual playlists tenho?"
Jarvis: "Your Spotify playlists:..."
```

### **play_playlist(playlist_name)**
```
Função: Reproduz uma playlist
Entrada: Nome da playlist (pode ser parcial)
Saída: Confirmação ou erro

Uso:
Você: "Toca 'Rock'"
Jarvis: "Now playing playlist: Rock Classics, sir."

Notas:
- Requer dispositivo Spotify ativo
- Match parcial funciona ("Rock" encontra "Rock Classics")
```

### **get_playlist_tracks(playlist_name, limit=10)**
```
Função: Lista músicas de uma playlist
Entrada: Nome da playlist, número de tracks a mostrar
Saída: Lista de músicas com artista e duração

Uso:
Você: "Mostra 20 músicas de 'Trabalho'"
Jarvis: "Tracks from 'Trabalho':..."

Padrão: mostra 10 músicas
Máximo: sem limite (mas recomendado ≤50)
```

---

## 🔄 Fluxo de Autenticação

### **Primeira Vez:**
```
1. Você: "Toca minha playlist de rock"
2. Jarvis: Tenta acessar playlists
3. Spotify redireciona para login
4. Você: Aceita as permissões
5. Jarvis: Acesso concedido
6. Token salvo localmente (*.cache)
```

### **Próximas Vezes:**
```
1. Token é reutilizado automaticamente
2. Sem necessidade de login novamente
3. (Token expira em ~1 hora, auto-renova)
```

---

## ⚙️ Configuração

### **Verificar Credenciais (.env)**
```
SPOTIFY_CLIENT_ID="seu_client_id"
SPOTIFY_CLIENT_SECRET="seu_client_secret"  
SPOTIFY_REDIRECT_URI="http://127.0.0.1:8888/callback"
```

### **Arquivo de Cache**
```
Localização: .cache (criado automaticamente)
Contém: Token de autenticação
NÃO comitar no Git
```

---

## 🎯 Casos de Uso

### **1. Música para Trabalhar**
```
Você: "Ativa playlist de trabalho"
Jarvis: (ativa)
Você: (trabalha ouvindo música)
Você: "Próxima música"
Jarvis: (avança)
```

### **2. Academia/Treino**
```
Você: "Toca Academia"
Jarvis: (ativa playlist energética)
Você: (treina)
Você: "Pausa" / "Play" conforme necessário
```

### **3. Descoberta**
```
Você: "Qual playlists tenho?"
Jarvis: (lista todas)
Você: "Qual é a maior?"
Jarvis: (busca a com mais músicas)
Você: "Toca essa"
Jarvis: (ativa)
```

### **4. Ambient/Background**
```
Você: "Que tem na playlist de relaxamento?"
Jarvis: (lista músicas)
Você: "Toca"
Jarvis: (ativa em background)
```

---

## 🐛 Troubleshooting

### **P: "Spotify device not found"**
A: Abra o aplicativo Spotify no seu PC antes de usar. O Jarvis precisa de um dispositivo ativo.

### **P: "Couldn't find playlist 'X'"**
A: Verifique o nome da playlist. O match é parcial, mas tente ser mais específico.

### **P: "Spotify credentials missing"**
A: Verifique se as variáveis estão corretas no `.env`

### **P: Preciso fazer login de novo?**
A: Não. O token é salvo em `.cache`. Apague esse arquivo se quiser fazer login de novo.

### **P: Posso compartilhar meu token?**
A: NÃO! O token em `.cache` é seu credencial. Nunca compartilhe.

---

## ✅ Checklist

- [x] Acessar playlists
- [x] Listar playlists
- [x] Ver músicas de playlist
- [x] Reproduzir playlist
- [x] Controlar playback
- [x] Permissões corretas
- [x] Autenticação OAuth
- [x] Cache de token

---

## 🚀 Recursos Futuros (Opcional)

1. **Criar/Editar Playlists**
   ```python
   def create_playlist(name, description)
   def add_track_to_playlist(playlist_id, track_uri)
   ```

2. **Recomendações Inteligentes**
   ```python
   def get_recommendations_for_playlist(playlist_name)
   def suggest_next_track()
   ```

3. **Análise de Playlists**
   ```python
   def get_playlist_stats(playlist_name)
   # Duração total, BPM médio, popularidade
   ```

4. **Favoritos/Liked Songs**
   ```python
   def get_liked_songs()
   def add_to_liked_songs(track_name)
   ```

---

## 📝 Exemplos Completos

### **Script 1: Explorar Playlists**
```
Você: "Me mostra um resumo de minhas playlists"
Jarvis:
  1. list_my_playlists() → Lista todas
  2. Para cada uma, mostra tamanho e descrição

Resultado:
"Você tem 5 playlists:
- Trabalho (42 faixas)
- Academia (67 faixas)
- Relaxamento (28 faixas)
- Festa (89 faixas)
- Clássicos (15 faixas)"
```

### **Script 2: Música Inteligente**
```
Você: "Qual é minha maior playlist?"
Jarvis: 
  1. list_my_playlists()
  2. Encontra a com mais tracks (Festa - 89)
  3. Toca automaticamente

Resultado: "Now playing: Festa, sir."
```

### **Script 3: Descoberta**
```
Você: "Quais músicas tem em Academia?"
Jarvis:
  1. get_playlist_tracks("academia")
  2. Mostra as 10 primeiras

Resultado: "Tracks from 'Academia':
🎵 Pump It Up by Elvis
🎵 Can't Stop by RHCP
..."
```

---

## 💡 Dicas Pro

1. **Match Parcial**: "toca rock" encontra "Rock Classics"
2. **Dinâmico**: Mudar playlist sem fechar Spotify
3. **Histórico**: Jarvis lembra qual playlist tocava
4. **Privado**: Suas playlists privadas são só suas

🎉 **Pronto para ouvir música com Jarvis!**
