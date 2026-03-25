"""
Инициализация SQLite и операции с коллекцией игр.

База создаётся при первом запуске; таблица заполняется демо-данными,
если она пуста.
"""

from __future__ import annotations

import os
import random
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "games.db"


def get_db_path() -> Path:
    """Путь к файлу БД из переменной окружения или по умолчанию рядом с кодом."""
    raw = os.environ.get("DATABASE_PATH", "").strip()
    return Path(raw) if raw else DEFAULT_DB_PATH


@contextmanager
def get_connection() -> Any:
    """Контекстное подключение с row_factory для dict-like строк."""
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """
    Создаёт таблицу и при необходимости заполняет демо-играми.

    Повторный сид выполнится только в пустой таблице. Чтобы пересоздать данные
    после смены каталога: удалите файл БД или том Docker (см. README: compose down -v).
    """
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS games (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                platform TEXT NOT NULL,
                genre TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'в библиотеке',
                hours_played REAL NOT NULL DEFAULT 0,
                rating REAL,
                notes TEXT
            )
            """
        )
        cur = conn.execute("SELECT COUNT(*) AS c FROM games")
        count = int(cur.fetchone()["c"])
        if count == 0:
            _seed_games(conn)


# Каталог демо-игр: реальные известные названия; статусы/часы/оценки — детерминированно от индекса.
_DEMO_CATALOG: list[tuple[str, str, str]] = [
    ("The Witcher 3: Wild Hunt", "PC", "RPG"),
    ("Cyberpunk 2077", "PC", "RPG"),
    ("Baldur's Gate 3", "PC", "RPG"),
    ("Elden Ring", "PlayStation 5", "RPG"),
    ("Dark Souls III", "PC", "RPG"),
    ("The Legend of Zelda: Breath of the Wild", "Nintendo Switch", "Приключения"),
    ("The Legend of Zelda: Tears of the Kingdom", "Nintendo Switch", "Приключения"),
    ("God of War Ragnarök", "PlayStation 5", "Экшен"),
    ("Red Dead Redemption 2", "PC", "Приключения"),
    ("Grand Theft Auto V", "PC", "Экшен"),
    ("Minecraft", "PC", "Песочница"),
    ("Stardew Valley", "PC", "Симулятор"),
    ("Hades", "PC", "Инди"),
    ("Hollow Knight", "PC", "Инди"),
    ("Celeste", "PC", "Платформер"),
    ("Portal 2", "PC", "Головоломка"),
    ("Half-Life: Alyx", "PC", "Шутер"),
    ("DOOM Eternal", "PC", "Шутер"),
    ("Counter-Strike 2", "PC", "Шутер"),
    ("Overwatch 2", "PC", "Шутер"),
    ("Valorant", "PC", "Шутер"),
    ("Fortnite", "PC", "Шутер"),
    ("Apex Legends", "PC", "Шутер"),
    ("Destiny 2", "PC", "Шутер"),
    ("Monster Hunter: World", "PC", "Экшен"),
    ("Nier: Automata", "PC", "RPG"),
    ("Persona 5 Royal", "PlayStation 5", "RPG"),
    ("Final Fantasy XIV Online", "PC", "RPG"),
    ("Dragon Age: Inquisition", "PC", "RPG"),
    ("Mass Effect Legendary Edition", "PC", "RPG"),
    ("Skyrim Special Edition", "PC", "RPG"),
    ("Fallout: New Vegas", "PC", "RPG"),
    ("Divinity: Original Sin 2", "PC", "RPG"),
    ("Pillars of Eternity II", "PC", "RPG"),
    ("Path of Exile", "PC", "RPG"),
    ("Diablo IV", "PC", "RPG"),
    ("Terraria", "PC", "Приключения"),
    ("Factorio", "PC", "Стратегия"),
    ("RimWorld", "PC", "Симулятор"),
    ("Cities: Skylines II", "PC", "Симулятор"),
    ("Euro Truck Simulator 2", "PC", "Симулятор"),
    ("Microsoft Flight Simulator", "PC", "Симулятор"),
    ("Civilization VI", "PC", "Стратегия"),
    ("Total War: Warhammer III", "PC", "Стратегия"),
    ("Crusader Kings III", "PC", "Стратегия"),
    ("Europa Universalis IV", "PC", "Стратегия"),
    ("Age of Empires IV", "PC", "Стратегия"),
    ("StarCraft II", "PC", "Стратегия"),
    ("Into the Breach", "PC", "Стратегия"),
    ("Slay the Spire", "PC", "Инди"),
    ("Dead Cells", "PC", "Инди"),
    ("Risk of Rain 2", "PC", "Инди"),
    ("Vampire Survivors", "PC", "Инди"),
    ("Undertale", "PC", "Инди"),
    ("Disco Elysium", "PC", "RPG"),
    ("Kentucky Route Zero", "PC", "Приключения"),
    ("Firewatch", "PC", "Приключения"),
    ("What Remains of Edith Finch", "PC", "Приключения"),
    ("Outer Wilds", "PC", "Приключения"),
    ("Subnautica", "PC", "Приключения"),
    ("No Man's Sky", "PC", "Приключения"),
    ("Sea of Thieves", "PC", "Приключения"),
    ("Deep Rock Galactic", "PC", "Кооперативный шутер"),
    ("Left 4 Dead 2", "PC", "Шутер"),
    ("Warframe", "PC", "Экшен"),
    ("War Thunder", "PC", "Симулятор"),
    ("World of Tanks", "PC", "Экшен"),
    ("Dota 2", "PC", "MOBA"),
    ("League of Legends", "PC", "MOBA"),
    ("Smite", "PC", "MOBA"),
    ("World of Warcraft", "PC", "MMORPG"),
    ("Guild Wars 2", "PC", "MMORPG"),
    ("Black Desert Online", "PC", "MMORPG"),
    ("Lost Ark", "PC", "MMORPG"),
    ("osu!", "PC", "Ритм-игра"),
    ("Beat Saber", "PC", "Ритм-игра"),
    ("Rocksmith+", "PC", "Ритм-игра"),
    ("Forza Horizon 5", "PC", "Гонки"),
    ("F1 24", "PC", "Гонки"),
    ("Need for Speed Unbound", "PC", "Гонки"),
    ("Assetto Corsa Competizione", "PC", "Гонки"),
    ("iRacing", "PC", "Гонки"),
    ("Gran Turismo 7", "PlayStation 5", "Гонки"),
    ("Mario Kart 8 Deluxe", "Nintendo Switch", "Гонки"),
    ("Resident Evil 4 Remake", "PC", "Хоррор"),
    ("Resident Evil Village", "PC", "Хоррор"),
    ("Silent Hill 2 Remake", "PlayStation 5", "Хоррор"),
    ("Dead Space Remake", "PC", "Хоррор"),
    ("Alien: Isolation", "PC", "Хоррор"),
    ("SOMA", "PC", "Хоррор"),
    ("Amnesia: The Bunker", "PC", "Хоррор"),
    ("Control", "PC", "Экшен"),
    ("Alan Wake 2", "PC", "Хоррор"),
    ("Marvel's Spider-Man Remastered", "PC", "Экшен"),
    ("Marvel's Spider-Man 2", "PlayStation 5", "Экшен"),
    ("Ratchet & Clank: Rift Apart", "PC", "Экшен"),
    ("Horizon Forbidden West", "PlayStation 5", "Экшен"),
    ("Ghost of Tsushima Director's Cut", "PC", "Экшен"),
    ("Sekiro: Shadows Die Twice", "PC", "Экшен"),
    ("Metal Gear Solid V", "PC", "Экшен"),
    ("Death Stranding Director's Cut", "PC", "Приключения"),
    ("Tunic", "PC", "Приключения"),
    ("Animal Crossing: New Horizons", "Nintendo Switch", "Симулятор"),
    ("Splatoon 3", "Nintendo Switch", "Шутер"),
    ("Super Mario Odyssey", "Nintendo Switch", "Платформер"),
    ("Super Smash Bros. Ultimate", "Nintendo Switch", "Файтинг"),
    ("Metroid Dread", "Nintendo Switch", "Платформер"),
    ("Pokémon Scarlet", "Nintendo Switch", "RPG"),
    ("Fire Emblem: Three Houses", "Nintendo Switch", "Стратегия"),
    ("Xenoblade Chronicles 3", "Nintendo Switch", "RPG"),
    ("Halo Infinite", "Xbox Series X|S", "Шутер"),
    ("Forza Motorsport", "Xbox Series X|S", "Гонки"),
    ("Starfield", "PC", "RPG"),
    ("Microsoft Solitaire Collection", "PC", "Казуальная"),
    ("Among Us", "PC", "Казуальная"),
    ("Fall Guys", "PC", "Казуальная"),
    ("Rocket League", "PC", "Спорт"),
    ("FIFA 24", "PC", "Спорт"),
    ("NBA 2K24", "PC", "Спорт"),
    ("EA Sports FC 24", "PC", "Спорт"),
    ("Street Fighter 6", "PC", "Файтинг"),
    ("Tekken 8", "PC", "Файтинг"),
    ("Mortal Kombat 1", "PC", "Файтинг"),
    ("Guilty Gear Strive", "PC", "Файтинг"),
    ("The Last of Us Part I", "PC", "Приключения"),
    ("Uncharted: Legacy of Thieves", "PC", "Приключения"),
    ("Ghostwire: Tokyo", "PC", "Экшен"),
]

_STATUSES = ("в библиотеке", "в процессе", "пройдена", "отложена")
_NOTES_POOL = (
    None,
    None,
    None,
    "Куплено в распродаже",
    "Проходил в коопе",
    "Жду DLC",
    "Лучше с геймпадом",
    "",
)


def _seed_games(conn: sqlite3.Connection) -> None:
    """Вставляет демо-данные: реальные названия игр, осмысленные платформа и жанр."""
    rng = random.Random(42)
    rows: list[tuple[Any, ...]] = []
    for i, (title, platform, genre) in enumerate(_DEMO_CATALOG):
        status = _STATUSES[i % len(_STATUSES)]
        hours = round(5.0 + (i % 37) * 2.7 + rng.random() * 8, 1)
        rating = round(7.0 + (i % 11) * 0.25, 1) if i % 5 != 0 else None
        note = _NOTES_POOL[i % len(_NOTES_POOL)]
        if note == "":
            note = None
        rows.append((title, platform, genre, status, hours, rating, note))
    conn.executemany(
        """
        INSERT INTO games (title, platform, genre, status, hours_played, rating, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


def row_to_game(row: sqlite3.Row) -> dict[str, Any]:
    """Преобразует строку БД в сериализуемый словарь."""
    return {
        "id": int(row["id"]),
        "title": row["title"],
        "platform": row["platform"],
        "genre": row["genre"],
        "status": row["status"],
        "hours_played": float(row["hours_played"]),
        "rating": float(row["rating"]) if row["rating"] is not None else None,
        "notes": row["notes"],
    }


def list_games() -> list[dict[str, Any]]:
    """Возвращает все игры по возрастанию id."""
    with get_connection() as conn:
        cur = conn.execute("SELECT * FROM games ORDER BY id")
        return [row_to_game(r) for r in cur.fetchall()]


def find_game_by_name(name: str) -> list[dict[str, Any]]:
    """Поиск по частичному совпадению названия (без учёта регистра)."""
    name = name.strip()
    if not name:
        return []
    pattern = f"%{name}%"
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM games WHERE title LIKE ? COLLATE NOCASE ORDER BY id",
            (pattern,),
        )
        return [row_to_game(r) for r in cur.fetchall()]


def find_games_by_platform(platform: str) -> list[dict[str, Any]]:
    """Фильтр по платформе (частичное совпадение)."""
    platform = platform.strip()
    if not platform:
        return []
    pattern = f"%{platform}%"
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM games WHERE platform LIKE ? COLLATE NOCASE ORDER BY id",
            (pattern,),
        )
        return [row_to_game(ro) for ro in cur.fetchall()]


def find_games_by_genre(genre: str) -> list[dict[str, Any]]:
    """Фильтр по жанру (частичное совпадение)."""
    genre = genre.strip()
    if not genre:
        return []
    pattern = f"%{genre}%"
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM games WHERE genre LIKE ? COLLATE NOCASE ORDER BY id",
            (pattern,),
        )
        return [row_to_game(ro) for ro in cur.fetchall()]


def find_games_by_status(status: str) -> list[dict[str, Any]]:
    """Фильтр по статусу (частичное совпадение)."""
    status = status.strip()
    if not status:
        return []
    pattern = f"%{status}%"
    with get_connection() as conn:
        cur = conn.execute(
            "SELECT * FROM games WHERE status LIKE ? COLLATE NOCASE ORDER BY id",
            (pattern,),
        )
        return [row_to_game(ro) for ro in cur.fetchall()]


def add_game(
    title: str,
    platform: str,
    genre: str,
    status: str = "в библиотеке",
    hours_played: float = 0.0,
    rating: float | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Добавляет игру и возвращает созданную запись."""
    title = title.strip()
    platform = platform.strip()
    genre = genre.strip()
    status = status.strip() or "в библиотеке"
    if not title or not platform or not genre:
        raise ValueError("Поля title, platform и genre обязательны.")
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO games (title, platform, genre, status, hours_played, rating, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title,
                platform,
                genre,
                status,
                float(hours_played),
                float(rating) if rating is not None else None,
                notes.strip() if notes else None,
            ),
        )
        gid = cur.lastrowid
        row = conn.execute("SELECT * FROM games WHERE id = ?", (gid,)).fetchone()
    return row_to_game(row)
