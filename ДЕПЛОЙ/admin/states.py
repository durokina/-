"""FSM states used by administrator forms."""

from aiogram.fsm.state import State, StatesGroup


class ContentStates(StatesGroup):
    value = State()


class ChannelStates(StatesGroup):
    value = State()


class MediaStates(StatesGroup):
    photo = State()
    caption = State()


class EventStates(StatesGroup):
    title = State()
    category = State()
    date = State()
    location = State()
    description = State()
    photo = State()


class NewsStates(StatesGroup):
    content = State()
