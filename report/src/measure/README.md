# Замеры для отчёта

Запускать из корня репозитория, с запущенной Ollama и моделью `qwen3-vl:8b-instruct`.

```powershell
# Prompt Log (таблица 14): 6 вариантов промпта × 12 заказов, ~1 мин на заказ
python report/src/measure/promptlog.py . report/src/measure/promptlog.json

# Тест-кейсы Qwen A1–A4, E1–E6 (таблица 18); нужна демо-база: python -m flowercheck.demo report/src/measure/demo.db
python report/src/measure/tc_qwen.py . report/src/measure/demo.db report/src/measure/tc_qwen.json

# Тест-кейсы Whisper W1–W6 уже прогнаны: tc_whisper.json
```

Результаты сохраняются после каждого варианта/кейса, прерванный замер продолжается с места остановки.
