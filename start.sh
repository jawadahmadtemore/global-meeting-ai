#!/bin/sh
set -e
if [ "$RUN_MIGRATIONS" = "true" ]; then
  python -m alembic upgrade head || echo "alembic failed, continuing with create_all"
fi
exec python -m app.main
