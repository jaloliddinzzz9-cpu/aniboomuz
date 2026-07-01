"""
AniBoomUZ — Foydalanuvchi menyusidagi ro'yxat tugmalari:
Yangi animelar, TOP animelar, Trending, Saqlangan (sevimlilar), Keyinroq ko'rish.
"""
from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from database.crud import get_or_create_user, get_user_favorites, get_user_watch_later
from database.engine import get_session
from handlers.user.catalog import render_catalog_page
from keyboards.movie import movie_list_kb
from utils.movie_display import send_movie_card

router = Router(name="lists")


# ---------------------------------------------------------------------------
# Yangi animelar (eng so'nggi qo'shilganlar)
# ---------------------------------------------------------------------------
@router.message(F.text == "🆕 Yangi animelar")
async def newest_movies(message: Message) -> None:
    await render_catalog_page(message, page=0, order_by="newest", callback_prefix="newest", title="🆕 Yangi animelar")


@router.callback_query(F.data.startswith("newest:"))
async def newest_movies_page(callback: CallbackQuery) -> None:
    page = int(callback.data.split(":")[1])
    await render_catalog_page(
        callback, page=page, edit=True, order_by="newest", callback_prefix="newest", title="🆕 Yangi animelar"
    )
    await callback.answer()


# ---------------------------------------------------------------------------
# TOP animelar (eng ko'p ko'rilgan)
# ---------------------------------------------------------------------------
@router.message(F.text == "🏆 TOP animelar")
async def top_movies(message: Message) -> None:
    await render_catalog_page(message, page=0, order_by="top", callback_prefix="top", title="🏆 TOP animelar")


@router.callback_query(F.data.startswith("top:"))
async def top_movies_page(callback: CallbackQuery) -> None:
    page = int(callback.data.split(":")[1])
    await render_catalog_page(callback, page=page, edit=True, order_by="top", callback_prefix="top", title="🏆 TOP animelar")
    await callback.answer()


# ---------------------------------------------------------------------------
# Trending (hozir mashhur bo'layotgan)
# ---------------------------------------------------------------------------
@router.message(F.text == "🔥 Trending")
async def trending_movies(message: Message) -> None:
    await render_catalog_page(message, page=0, order_by="trending", callback_prefix="trending", title="🔥 Trending")


@router.callback_query(F.data.startswith("trending:"))
async def trending_movies_page(callback: CallbackQuery) -> None:
    page = int(callback.data.split(":")[1])
    await render_catalog_page(
        callback, page=page, edit=True, order_by="trending", callback_prefix="trending", title="🔥 Trending"
    )
    await callback.answer()


# ---------------------------------------------------------------------------
# Saqlangan (sevimlilar)
# ---------------------------------------------------------------------------
@router.message(F.text == "❤️ Saqlangan")
async def show_favorites(message: Message) -> None:
    async with get_session() as session:
        user = await get_or_create_user(session, message.from_user.id, message.from_user.username, message.from_user.full_name)
        movies = await get_user_favorites(session, user.id)

    if not movies:
        await message.answer("❤️ Sizda hali sevimli animelar yo'q.\n\nAnime kartochkasida \"❤️ Sevimlilarga qo'shish\" tugmasini bosing.")
        return

    text = "❤️ <b>Sevimli animelaringiz</b>\n\nTanlang:"
    await message.answer(text, reply_markup=movie_list_kb(movies, page=0, total_pages=1, prefix="favlist"))


# ---------------------------------------------------------------------------
# Keyinroq ko'rish
# ---------------------------------------------------------------------------
@router.message(F.text == "🕘 Keyinroq ko'rish")
async def show_watch_later(message: Message) -> None:
    async with get_session() as session:
        user = await get_or_create_user(session, message.from_user.id, message.from_user.username, message.from_user.full_name)
        movies = await get_user_watch_later(session, user.id)

    if not movies:
        await message.answer("🕘 Sizda hali \"Keyinroq ko'rish\" ro'yxatida anime yo'q.\n\nAnime kartochkasida \"🕘 Keyinroq ko'rish\" tugmasini bosing.")
        return

    text = "🕘 <b>Keyinroq ko'rish ro'yxati</b>\n\nTanlang:"
    await message.answer(text, reply_markup=movie_list_kb(movies, page=0, total_pages=1, prefix="wllist"))


# ---------------------------------------------------------------------------
# Ro'yxatdan anime tanlash — kartochkani ochish
# ---------------------------------------------------------------------------
@router.callback_query(F.data.startswith("open_movie:"))
async def open_movie_from_list(callback: CallbackQuery) -> None:
    from database.crud import get_movie_by_id

    movie_id = int(callback.data.split(":")[1])
    async with get_session() as session:
        movie = await get_movie_by_id(session, movie_id)
        if movie is None:
            await callback.answer("❌ Anime topilmadi", show_alert=True)
            return
        user = await get_or_create_user(session, callback.from_user.id, callback.from_user.username, callback.from_user.full_name)
        await send_movie_card(callback, movie, session, user.id)

    await callback.answer()
