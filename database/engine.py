"""
AniBoomUZ — DB ulanish va session boshqaruvi (async SQLAlchemy + aiosqlite).
"""
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import config
from database.models import Base

engine = create_async_engine(f"sqlite+aiosqlite:///{config.DB_PATH}", echo=False)
async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

# Eski bazalarga (yangi ustun qo'shilishidan oldin yaratilgan) qo'shiladigan ustunlar.
# SQLite'da create_all() faqat yangi jadval yaratadi, mavjud jadvalga ustun qo'shmaydi —
# shuning uchun bu yerda qo'lda ALTER TABLE qilinadi (faqat ustun mavjud bo'lmasa).
_MOVIES_TABLE_MIGRATIONS = [
    ("total_episodes", "ALTER TABLE movies ADD COLUMN total_episodes INTEGER"),
    ("status", "ALTER TABLE movies ADD COLUMN status VARCHAR(16) DEFAULT 'completed'"),
]


async def _migrate_movies_table(conn) -> None:
    result = await conn.execute(text("PRAGMA table_info(movies)"))
    existing_columns = {row[1] for row in result.fetchall()}
    for column_name, alter_sql in _MOVIES_TABLE_MIGRATIONS:
        if column_name not in existing_columns:
            await conn.execute(text(alter_sql))
    # Eski yozuvlarda status NULL bo'lib qolmasligi uchun
    await conn.execute(text("UPDATE movies SET status = 'completed' WHERE status IS NULL"))


async def init_db() -> None:
    """Bot birinchi marta ishga tushganda jadvallarni yaratadi (va eski bazani yangilaydi)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await _migrate_movies_table(conn)


@asynccontextmanager
async def get_session():
    """Handlerlarda `async with get_session() as session:` ko'rinishida ishlatiladi."""
    async with async_session() as session:
        yield session
