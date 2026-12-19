#!/bin/sh
# Runs inside the api image (scripts/test-all.ps1 starts it): every api test, including the database tests,
# against the separate bharat_test database. Cloud API keys are blanked so no test can call Groq or Gemini.
pip install -q pytest==8.3.4 pytest-cov==6.0.0 >/dev/null 2>&1
TEST_DATABASE_URL="$(python -c 'import os, urllib.parse as u; print("postgresql://%s:%s@db:5432/bharat_test" % (u.quote(os.environ["POSTGRES_USER"], safe=""), u.quote(os.environ["POSTGRES_PASSWORD"], safe="")))')"
export TEST_DATABASE_URL
export DATABASE_URL="$TEST_DATABASE_URL" OLLAMA_URL=http://ollama:11434 UPLOAD_DIR=/tmp/uploads GEMINI_API_KEY= GROQ_API_KEY=
# Extra arguments pick tests, e.g. "tests/test_share.py tests/test_share_db.py" (default: every test).
# With no arguments the whole suite runs with a coverage report of the backend (api/app), saved to
# docs/results/coverage.txt; it fails if coverage drops under 60% (NFR).
cd /w
if [ "$#" -eq 0 ]; then
  python -m pytest -q -p no:cacheprovider tests --cov=api/app --cov-report=term --cov-fail-under=60 > /tmp/pytest.txt 2>&1
  status=$?
  cat /tmp/pytest.txt
  sed -n '/coverage: platform/,/^TOTAL/p' /tmp/pytest.txt > docs/results/coverage.txt
  exit $status
fi
python -m pytest -q -p no:cacheprovider "$@"
