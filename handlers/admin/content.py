"""
AniBoomUZ — Admin: Anime qo'shish va Qism qo'shish handlerlari.

Bu handlerlar ham komanda (/addmovie, /addepisode), ham admin panel tugmasi
(adm:add_movie, adm:add_episode) orqali ishga tushadi.

Eng muhim qism: "Qism qo'shish" — admin mavjud anime kodini kiritadi,
yangi video yuboradi va u avtomatik navbatdagi qism sifatida (2-qism, 3-qism...)
o'sha Movie'ga biriktiriladi. Bu orqali "1-qism chiqqan anime keyin 2-qismi
chiqishi mumkin" degan talab to'liq qoplanadi.
"""
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from database.crud import (
    add_episode,
    get_movie_by_code,
    get_movie_by_id,
    get_or_create_genre,
    update_movie_field,
)
from database.engine import get_session
from database.models import Movie
from keyboards.admin_panel import admin_main_kb, cancel_fsm_kb, finish_early_or_cancel_kb, skip_or_cancel_kb
from states.admin_states import AddEpisode, AddMovie
from utils.channel_post import post_movie_to_channel
from utils.filters import IsAdmin

router = Router(name="admin_content")
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


# ===========================================================================
# ANIME QO'SHISH (yangi Movie + uning 1-qismi)
# ===========================================================================
async def _start_add_movie(target, state: FSMContext) -> None:
    await state.set_state(AddMovie.waiting_poster)
    text = "🖼 Anime posterini (rasm) yuboring."
    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=cancel_fsm_kb())
        await target.answer()
    else:
        await target.answer(text, reply_markup=cancel_fsm_kb())


@router.message(Command("addmovie"))
async def add_movie_cmd(message: Message, state: FSMContext) -> None:
    await _start_add_movie(message, state)


@router.callback_query(F.data == "adm:add_movie")
async def add_movie_cb(callback: CallbackQuery, state: FSMContext) -> None:
    await _start_add_movie(callback, state)


@router.message(AddMovie.waiting_poster, F.photo)
async def add_movie_poster(message: Message, state: FSMContext) -> None:
    await state.update_data(poster_file_id=message.photo[-1].file_id)
    await state.set_state(AddMovie.waiting_title)
    await message.answer("✏️ Anime nomini yuboring.", reply_markup=cancel_fsm_kb())


@router.message(AddMovie.waiting_poster)
async def add_movie_poster_invalid(message: Message) -> None:
    await message.answer("❌ Iltimos, rasm (poster) yuboring.", reply_markup=cancel_fsm_kb())


@router.message(AddMovie.waiting_title, F.text)
async def add_movie_title(message: Message, state: FSMContext) -> None:
    await state.update_data(title=message.text.strip())
    await state.set_state(AddMovie.waiting_code)
    await message.answer(
        "🔢 Anime kodini yuboring (masalan: 1001). Bu kod orqali foydalanuvchilar qidiradi.",
        reply_markup=cancel_fsm_kb(),
    )


@router.message(AddMovie.waiting_code, F.text.regexp(r"^\d{1,16}$"))
async def add_movie_code(message: Message, state: FSMContext) -> None:
    code = message.text.strip()
    async with get_session() as session:
        existing = await get_movie_by_code(session, code)
    if existing:
        await message.answer(f"❌ Bu kod (<code>{code}</code>) band. Boshqa kod kiriting.", reply_markup=cancel_fsm_kb())
        return

    await state.update_data(code=code)
    await state.set_state(AddMovie.waiting_genre)
    await message.answer("🎭 Janrni yuboring (masalan: Jangari, Drama, Komediya).", reply_markup=cancel_fsm_kb())


@router.message(AddMovie.waiting_code)
async def add_movie_code_invalid(message: Message) -> None:
    await message.answer("❌ Kod faqat raqamlardan iborat bo'lishi kerak. Qaytadan kiriting.", reply_markup=cancel_fsm_kb())


@router.message(AddMovie.waiting_genre, F.text)
async def add_movie_genre(message: Message, state: FSMContext) -> None:
    await state.update_data(genre_name=message.text.strip())
    await state.set_state(AddMovie.waiting_year)
    await message.answer(
        "📅 Chiqarilgan yilini yuboring (masalan: 2024).",
        reply_markup=skip_or_cancel_kb("adm:skip_year"),
    )


@router.callback_query(AddMovie.waiting_year, F.data == "adm:skip_year")
async def add_movie_year_skip_cb(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(year=None)
    await state.set_state(AddMovie.waiting_description)
    await callback.message.edit_text(
        "📝 Qisqacha tavsif yuboring.", reply_markup=skip_or_cancel_kb("adm:skip_description")
    )
    await callback.answer()


@router.message(AddMovie.waiting_year, F.text.regexp(r"^\d{4}$"))
async def add_movie_year(message: Message, state: FSMContext) -> None:
    await state.update_data(year=int(message.text.strip()))
    await state.set_state(AddMovie.waiting_description)
    await message.answer(
        "📝 Qisqacha tavsif yuboring.", reply_markup=skip_or_cancel_kb("adm:skip_description")
    )


@router.message(AddMovie.waiting_year)
async def add_movie_year_invalid(message: Message) -> None:
    await message.answer(
        "❌ Yil 4 xonali raqam bo'lishi kerak (masalan 2024).",
        reply_markup=skip_or_cancel_kb("adm:skip_year"),
    )


@router.callback_query(AddMovie.waiting_description, F.data == "adm:skip_description")
async def add_movie_desc_skip_cb(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(description=None)
    await state.set_state(AddMovie.waiting_total_episodes)
    await callback.message.edit_text(
        "🔢 Bu anime nechta qismdan iborat bo'ladi?\n\n"
        "Agar hali barcha qismlar chiqmagan bo'lsa ham, umumiy rejalashtirilgan sonini yozing "
        "(masalan: <code>12</code>). Agar bitta film/OVA bo'lsa — <code>1</code> deb yozing.",
        reply_markup=cancel_fsm_kb(),
    )
    await callback.answer()


@router.message(AddMovie.waiting_description, F.text)
async def add_movie_description(message: Message, state: FSMContext) -> None:
    await state.update_data(description=message.text.strip())
    await state.set_state(AddMovie.waiting_total_episodes)
    await message.answer(
        "🔢 Bu anime nechta qismdan iborat bo'ladi?\n\n"
        "Agar hali barcha qismlar chiqmagan bo'lsa ham, umumiy rejalashtirilgan sonini yozing "
        "(masalan: <code>12</code>). Agar bitta film/OVA bo'lsa — <code>1</code> deb yozing.",
        reply_markup=cancel_fsm_kb(),
    )


@router.message(AddMovie.waiting_total_episodes, F.text.regexp(r"^\d{1,4}$"))
async def add_movie_total_episodes(message: Message, state: FSMContext) -> None:
    total = int(message.text.strip())
    if total < 1:
        await message.answer("❌ Kamida 1 ta qism bo'lishi kerak.", reply_markup=cancel_fsm_kb())
        return

    await state.update_data(total_episodes=total, current_part=1)
    await state.set_state(AddMovie.waiting_video)
    await message.answer(
        f"🎥 Endi <b>1-qism</b> videosini yuboring (jami {total} ta qism rejalashtirilgan).",
        reply_markup=cancel_fsm_kb(),
    )


@router.message(AddMovie.waiting_total_episodes)
async def add_movie_total_episodes_invalid(message: Message) -> None:
    await message.answer(
        "❌ Butun son kiriting (masalan: 12). Agar bitta bo'lsa — 1 deb yozing.",
        reply_markup=cancel_fsm_kb(),
    )


@router.message(AddMovie.waiting_video, F.video)
async def add_movie_video(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    total = data["total_episodes"]
    current_part = data["current_part"]

    async with get_session() as session:
        if "movie_id" not in data:
            genre = await get_or_create_genre(session, data["genre_name"])
            movie = Movie(
                code=data["code"],
                title=data["title"],
                description=data.get("description"),
                year=data.get("year"),
                poster_file_id=data["poster_file_id"],
                genre_id=genre.id,
                total_episodes=total,
                status="ongoing" if total > 1 else "completed",
            )
            session.add(movie)
            await session.commit()
            await session.refresh(movie)
            await state.update_data(movie_id=movie.id)
            movie_id = movie.id
        else:
            movie_id = data["movie_id"]

        await add_episode(session, movie_id=movie_id, file_id=message.video.file_id, title=f"{current_part}-qism")

    if current_part < total:
        next_part = current_part + 1
        await state.update_data(current_part=next_part)
        await message.answer(
            f"✅ {current_part}-qism qo'shildi. ({current_part}/{total})\n\n"
            f"🎥 Endi <b>{next_part}-qism</b> videosini yuboring.",
            reply_markup=finish_early_or_cancel_kb(),
        )
        return

    # Barcha rejalashtirilgan qismlar qo'shildi — anime "tugallangan" deb belgilanadi
    await _finalize_add_movie(message, state, status="completed")


@router.callback_query(AddMovie.waiting_video, F.data == "adm:finish_movie_early")
async def add_movie_finish_early_cb(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if "movie_id" not in data:
        await callback.answer("❌ Hali birorta qism yuklanmagan.", show_alert=True)
        return
    await _finalize_add_movie(callback, state, status="ongoing")


async def _finalize_add_movie(target, state: FSMContext, status: str) -> None:
    """Anime qo'shish jarayonini yakunlaydi: statusni belgilaydi, kanalga post yuboradi."""
    data = await state.get_data()
    async with get_session() as session:
        await update_movie_field(session, data["movie_id"], "status", status)
        movie = await get_movie_by_id(session, data["movie_id"])
        bot = target.bot
        await post_movie_to_channel(bot, movie, is_new_episode=False)

    parts_added = len(movie.episodes)
    total = data["total_episodes"]
    await state.clear()

    if status == "completed":
        status_line = f"✅ Tugallangan ({parts_added} qism)"
    else:
        status_line = f"🟡 Davom etmoqda: {parts_added}/{total}"

    text = (
        f"✅ <b>{data['title']}</b> muvaffaqiyatli qo'shildi!\n"
        f"🔢 Kod: <code>{data['code']}</code>\n"
        f"{status_line}"
    )

    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=admin_main_kb())
        await target.answer()
    else:
        await target.answer(text, reply_markup=admin_main_kb())


@router.message(AddMovie.waiting_video)
async def add_movie_video_invalid(message: Message) -> None:
    await message.answer("❌ Iltimos, video fayl yuboring.", reply_markup=finish_early_or_cancel_kb())


# ===========================================================================
# QISM QO'SHISH — mavjud animega yangi qism (2-qism, 3-qism...) biriktirish
# ===========================================================================
async def _start_add_episode(target, state: FSMContext) -> None:
    await state.set_state(AddEpisode.waiting_code)
    text = "🔢 Qism qo'shmoqchi bo'lgan animening kodini yuboring."
    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=cancel_fsm_kb())
        await target.answer()
    else:
        await target.answer(text, reply_markup=cancel_fsm_kb())


@router.message(Command("addepisode"))
async def add_episode_cmd(message: Message, state: FSMContext) -> None:
    await _start_add_episode(message, state)


@router.callback_query(F.data == "adm:add_episode")
async def add_episode_cb(callback: CallbackQuery, state: FSMContext) -> None:
    await _start_add_episode(callback, state)


@router.message(AddEpisode.waiting_code, F.text.regexp(r"^\d{1,16}$"))
async def add_episode_code(message: Message, state: FSMContext) -> None:
    code = message.text.strip()
    async with get_session() as session:
        movie = await get_movie_by_code(session, code)

    if movie is None:
        await message.answer(
            f"❌ <code>{code}</code> kodli anime topilmadi. Qaytadan urinib ko'ring.",
            reply_markup=cancel_fsm_kb(),
        )
        return

    existing_parts = len(movie.episodes)
    await state.update_data(movie_id=movie.id, movie_title=movie.title, next_part=existing_parts + 1)
    await state.set_state(AddEpisode.waiting_video)

    if movie.total_episodes:
        progress = f" (hozir {existing_parts}/{movie.total_episodes} qism bor)"
    else:
        progress = f" (hozir {existing_parts} ta qism bor)"

    await message.answer(
        f"🎬 <b>{movie.title}</b> topildi{progress}.\n\n"
        f"🎥 Endi <b>{existing_parts + 1}-qism</b> uchun video faylni yuboring.",
        reply_markup=cancel_fsm_kb(),
    )


@router.message(AddEpisode.waiting_code)
async def add_episode_code_invalid(message: Message) -> None:
    await message.answer("❌ Kod faqat raqamlardan iborat. Qaytadan kiriting.", reply_markup=cancel_fsm_kb())


@router.message(AddEpisode.waiting_video, F.video)
async def add_episode_video(message: Message, state: FSMContext) -> None:
    await state.update_data(file_id=message.video.file_id)
    await state.set_state(AddEpisode.waiting_title)
    data = await state.get_data()
    await message.answer(
        f"📝 Bu qismga nom bering (masalan: \"{data['next_part']}-qism\" yoki \"Final\").",
        reply_markup=skip_or_cancel_kb("adm:skip_episode_title"),
    )


@router.message(AddEpisode.waiting_video)
async def add_episode_video_invalid(message: Message) -> None:
    await message.answer("❌ Iltimos, video fayl yuboring.", reply_markup=cancel_fsm_kb())


@router.callback_query(AddEpisode.waiting_title, F.data == "adm:skip_episode_title")
async def add_episode_title_skip_cb(callback: CallbackQuery, state: FSMContext) -> None:
    await _finalize_episode(callback, state, title=None)


@router.message(AddEpisode.waiting_title, F.text)
async def add_episode_title(message: Message, state: FSMContext) -> None:
    await _finalize_episode(message, state, title=message.text.strip())


async def _finalize_episode(target, state: FSMContext, title: str | None) -> None:
    data = await state.get_data()
    final_title = title or f"{data['next_part']}-qism"

    async with get_session() as session:
        await add_episode(session, movie_id=data["movie_id"], file_id=data["file_id"], title=final_title)

        movie = await get_movie_by_id(session, data["movie_id"])

        # Agar jami qism soni ma'lum bo'lsa — statusni avtomatik yangilaymiz
        if movie.total_episodes:
            new_status = "completed" if len(movie.episodes) >= movie.total_episodes else "ongoing"
            if movie.status != new_status:
                await update_movie_field(session, movie.id, "status", new_status)
                movie = await get_movie_by_id(session, movie.id)

        bot = target.bot if isinstance(target, CallbackQuery) else target.bot
        await post_movie_to_channel(bot, movie, is_new_episode=True)

    await state.clear()

    parts_added = len(movie.episodes)
    if movie.total_episodes:
        if movie.status == "completed":
            progress_line = f"✅ Tugallangan ({parts_added}/{movie.total_episodes})"
        else:
            progress_line = f"🟡 Davom etmoqda: {parts_added}/{movie.total_episodes}"
    else:
        progress_line = f"📺 Jami qismlar: {parts_added}"

    text = (
        f"✅ <b>{data['movie_title']}</b> uchun <b>{final_title}</b> muvaffaqiyatli qo'shildi!\n"
        f"{progress_line}\n\n"
        f"Foydalanuvchilar endi anime kodini yuborganda barcha qismlarni ko'rishadi."
    )

    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=admin_main_kb())
        await target.answer()
    else:
        await target.answer(text, reply_markup=admin_main_kb())


# ===========================================================================
# Bekor qilish
# ===========================================================================
@router.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext) -> None:
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("Bekor qilinadigan amal yo'q.")
        return
    await state.clear()
    await message.answer("❌ Amal bekor qilindi.", reply_markup=admin_main_kb())


@router.callback_query(F.data == "adm:cancel_fsm")
async def cancel_fsm_cb(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("❌ Amal bekor qilindi.", reply_markup=admin_main_kb())
    await callback.answer()
