import asyncio
import hashlib
import os
from datetime import datetime
from collections import Counter
import json
import pathlib

import aiohttp
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message

load_dotenv()
WEATHER_API_KEY = os.getenv('WEATHER_API_KEY')
BOT_TOKEN = os.getenv('BOT_TOKEN')
TODOS_FILE = pathlib.Path('todos.json')

stats = {
    'start_time': datetime.now(),
    'users': set(),
    'commands': Counter(),
}


def load_todos():
    if not TODOS_FILE.exists():
        return {}

    with open(TODOS_FILE, 'r') as file:
        return json.load(file)


def save_todos():
    with open(TODOS_FILE, 'w') as file:
        json.dump(todos, file)


todos = load_todos()


async def cmd_start(message: Message):
    await message.answer(
        """Привет! Я УниПомощник
        
/start, /help - показать это сообщение
/todo - показать список задач
/weather - показать погоду
/rate - показать курс обмена
/stats - статистика бота
""")


async def cmd_todo(message: Message):
    user_id = str(message.from_user.id)
    command = message.text.split(maxsplit=2)

    if len(command) < 2:
        await message.answer("""
/todo add <текст> — добавить задачу
/todo list — показать задачи
/todo done <id> — отметить выполненной
""")
        return

    if command[1] == 'add':
        user_todos = todos.get(user_id, [])
        index = str(len(user_todos) + 1)
        todo = {
            "id": index,
            "text": command[2],
            "done": False,
            "created_at": datetime.now().isoformat(),
        }
        todos[user_id] = user_todos + [todo]

        save_todos()
        await message.answer(f"Задача успешно добавлена под номером {index}")


    elif command[1] == 'list':
        user_todos = todos.get(user_id, [])
        todo_list = ''
        if user_todos:
            for element in user_todos:
                index, text, done, created_at = element.values()
                created_at = datetime.fromisoformat(created_at)
                todo_list += f"{index}. {text}. Статус: {'выполнено' if done else 'не выполнено'}. Создана {created_at.strftime("%d.%m.%Y")} в {created_at.strftime("%H:%M")} \n"
        else:
            todo_list = 'Вы еще не запланировали ни одной задачи'

        await message.answer(todo_list)

    elif command[1] == 'done':
        if len(command) != 3:
            await message.answer(f"Некорректный ввод данных. Попробуйте ещё раз")
            return

        if todos.get(user_id, []):
            index = command[2]
            for i in range(len(todos[user_id])):
                if todos[user_id][i]["id"] == index:
                    todos[user_id][i]["done"] = True
                    save_todos()
                    await message.answer(f"Задача номер {index} помечена как выполненная. Поздравляем!")
                    return
            await message.answer(f"У вас еще нет задачи под номером {index}")
        else:
            await message.answer("Вы пока не запланировали ни одной задачи, попробуйте начать!")


async def cmd_weather(message: Message):
    command = message.text.split(maxsplit=1)

    if len(command) < 2:
        await message.answer("""
/weather <город> - узнать погоду
""")
        return

    city = command[1]
    url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&APPID={WEATHER_API_KEY}&units=metric&lang=ru"

    async with aiohttp.ClientSession() as session:
        for _ in range(3):
            response = await session.get(url)

            if response.status == 404:
                await message.answer("Город не найден")
                break
            elif response.status == 200:
                weather = await response.json()
                await message.answer(f"""
Сейчас в городе {weather['name']}, {weather['sys']['country']}:
Температура {weather['main']['temp']}°C, {weather['weather'][0]['description']} 
Влажность - {weather['main']['humidity']}%, скорость ветра - {weather['wind']['speed']} м/с""")
                break
            else:
                await asyncio.sleep(1)
        else:
            await message.answer(f"Не получилось найти погоду {city}")


async def cmd_rate(message: Message):
    command = message.text.split()
    if len(command) < 3:
        await message.answer("/rate <BASE> <SYM1,SYM2,...> — курсы валют")
        return

    base = command[1].upper()
    symbols = command[2].upper()

    url = f"https://api.frankfurter.dev/v1/latest?base={base}&symbols={symbols}"

    async with aiohttp.ClientSession() as session:
        response = await session.get(url)
        if response.status == 200:
            data = await response.json()
            text = "Курсы валют:\n"
            for (symbol, rate) in data['rates'].items():
                text += f"1 {data['base']} -> {rate} {symbol}"
            await message.answer(text)
        else:
            await message.answer("Ошибка получения курса валют")


async def cmd_stats(message: Message):
    uptime = datetime.now() - stats['start_time']
    hours = int(uptime.total_seconds() // 3600)
    minutes = int((uptime.total_seconds() % 3600) // 60)
    file_size = None

    if TODOS_FILE.exists():
        file_size = TODOS_FILE.stat().st_size

    text = f"""Статистика бота

Время работы: {hours}ч. {minutes}м.
Пользователей: {len(stats['users'])}
Команды: {", ".join(f"{command} - {count}" for (command, count) in stats['commands'].most_common())}
Размер: {f'{file_size / 1024} кбайт' if file_size is not None else "файл ещё не создан"}
    """

    await message.answer(text)


async def handle_file(message: Message, bot: Bot):
    if message.document:
        file = message.document
        file_name = file.file_name
    elif message.photo:
        file = message.photo[-1]
        file_name = f"photo_{file.file_id}.jpg"
    elif message.video:
        file = message.video
        file_name = file.file_name or f"video_{file.file_id}.mp4"
    elif message.audio:
        file = message.audio
        file_name = file.file_name or f"audio_{file.file_id}.mp3"

    file_size = file.file_size
    file_id = file.file_id

    file_info = await bot.get_file(file_id)
    file_bytes = await bot.download_file(file_info.file_path)
    sha256_hash = hashlib.sha256(file_bytes.read()).hexdigest()

    await message.answer(f"""
Название файла: {file_name}

Размер: {file_size} байт

SHA-256: {sha256_hash}""")


async def collect_stats(handler, message: Message, data: dict):
    stats['users'].add(message.from_user.id)

    response = await handler(message, data)

    stats['commands'][message.text.split()[0]] += 1

    return response


async def main():
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()

    dp.message.middleware(collect_stats)
    dp.message.register(cmd_start, Command('start'))
    dp.message.register(cmd_start, Command('help'))
    dp.message.register(cmd_todo, Command('todo'))
    dp.message.register(cmd_weather, Command('weather'))
    dp.message.register(cmd_rate, Command('rate'))
    dp.message.register(cmd_stats, Command('stats'))
    dp.message.register(handle_file, F.document | F.photo | F.video | F.audio)

    await dp.start_polling(bot)


if __name__ == '__main__':
    asyncio.run(main())
