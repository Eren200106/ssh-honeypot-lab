# SSH-honeypot + ML талдау (лабораториялық нұсқа)

Бір күндік, VPS-сыз нұсқа: Cowrie **локалды Docker-де**, шабуылдарды өзіңіз симуляциялайсыз,
қалған конвейер (парсер → SQLite → кластерлеу → ATT&CK → A/B → дашборд) толық жұмыс істейді.

> ⚠ **Адалдық ережесі.** `SYNTHETIC_cowrie.json` және лабораториялық шабуылдар — **нақты интернет шабуылы емес**.
> Есепте, презентацияда және дашбордта осылай аталуы керек. Нақты деп көрсетпеңіз.

## 1. Жылдам бастау (VS Code, Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # ANON_SALT-ты өзгертіңіз

python run_all.py --synthetic 700   # лог жасау + бүкіл конвейер (~1 минут)
streamlit run dashboard/app.py      # дашборд
```
Нәтижелер: `outputs/` (clusters.png, attack_heatmap.png, ml_metrics.json, ab_results.json ...).
`data/processed/sessions.db` — SQLite база.

## 2. Docker-лаб (Cowrie-ге локалды шабуыл)

> Бұл бөлік менің ортамда іске қосып тексерілмеді (Docker жоқ). Қате шықса, соңғы жолдарды көрсетіңіз.

```powershell
docker compose up -d --build
docker compose exec attacker python attack.py --sessions 150
docker compose cp cowrie:/cowrie/cowrie-git/var/log/cowrie/cowrie.json data/raw/lab_cowrie.json
python run_all.py
```
- Желі `internal: true`: контейнерлер интернетке шықпайды, порт хостқа ашылмайды.
- `attack.py` тек `cowrie/localhost/127.0.0.1` хосттарына қосылады.
- Нақты Cowrie логында `ab_group` өрісі жоқ -> A/B талдау өткізілмейді (синтетикада ғана бар).
- Cowrie әдепкі логин-парольді қабылдауы нұсқаға байланысты; сәтті кіру саны аз болса `userdb.txt` баптаңыз.
- Синтетиканы бөлек ұстау үшін `data/raw/SYNTHETIC_cowrie.json` өшіріңіз (БД-да `data_source` бағаны бар).

## 3. Талаптармен сәйкестік

| ФТ | Қайда | Күйі |
|---|---|---|
| ФТ-1 Honeypot | `docker-compose.yml` | Локалды Cowrie, JSON лог. **Интернеттегі VPS жоқ**, Telegram-мониторинг жоқ |
| ФТ-2 Деректер | `src/parse_logs.py`, `src/normalize.py` | Сессия жинау, `<IP> <URL> <HASH> <KEY>`, IP анонимизация. **SQLite** (PostgreSQL емес, есепте негізделуі керек) |
| ФТ-3 ML | `src/features_cluster.py` | TF-IDF + сандық белгілер, K-Means, HDBSCAN, silhouette, Davies–Bouldin, UMAP (орнатылса, әйтпесе PCA). Эмбеддинг: `--embeddings`. BERTopic орнына TF-IDF үздік терминдер |
| ФТ-4 ATT&CK | `src/attack_mapping.py`, `scripts/` | 20 ереже. LLM-белгілеу Ollama болса ғана. Қолмен белгілеу + precision/recall/kappa скрипттері бар |
| ФТ-5 LLM + A/B | `src/llm_terminal.py`, `src/ab_test.py` | Автономды LLM-терминал (кэш, сессия күйі, injection қорғанысы), Mann–Whitney U. **Cowrie-ге енгізілмеген** |
| ФТ-6 Дашборд | `dashboard/app.py` | KPI, күн бойынша, топ логин/пароль, кластерлер, ATT&CK, A/B. Карта жоқ (лаб IP геолокациясыз) |

## 4. Қолмен белгілеу

```powershell
python scripts/make_labeling_sample.py --n 50
# outputs/labeling_sheet.csv ашып, manual_techniques бағанына ID жазыңыз (мысалы T1082;T1105),
# outputs/technique_reference.json ішінен қараңыз. Авторазметка жасырылған.
python scripts/evaluate_labeling.py
```

## 5. Шектеулер (есепке жазыңыз)

- Деректер: синтетикалық + лабораториялық; 2 апталық нақты жинау жасалмады (1 күн).
- A/B: синтетикада `--llm-effect 0` (әдепкі) = LLM әсері жоқ деген нөлдік гипотеза, сондықтан нәтиже «айырмашылық жоқ».
  `--llm-effect 0.3` сияқты мән қойсаңыз, айырмашылық **өзіңіз енгізген жорамал**, эксперимент нәтижесі емес.
- LLM-модуль Cowrie ішінде емес, автономды; әдепкі backend `mock`. Нақты LLM үшін Ollama + `LLM_BACKEND=ollama`.
- Кластерлеу сапасы синтетикада ground truth-пен (ARI) тексеріледі, нақты деректе бұл жоқ.
- Рөлдер: жалғыз орындалды (А + Б).

## 6. Файлдар

```
src/           парсер, нормализация, ML, ATT&CK, LLM, A/B
scripts/       қолмен белгілеу, бағалау, кідіріс өлшемі
dashboard/     Streamlit
attacker/      лаб шабуыл симуляторы (тек лаб хосттары)
SAFETY_CHECKLIST.md   REPORT_TEMPLATE.md
```
