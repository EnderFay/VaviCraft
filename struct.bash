mkdir -p backend/app/api backend/app/services

mkdir frontend

touch backend/requirements.txt backend/.env.example backend/.gitignore

touch backend/app/__init__.py backend/app/main.py backend/app/config.py
touch backend/app/api/__init__.py backend/app/api/projects.py
touch backend/app/services/__init__.py backend/app/services/ai_engine.py touch backend/app/services/docker_ops.py

touch README.md .gitignore
