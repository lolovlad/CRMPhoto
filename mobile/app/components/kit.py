from kivy.animation import Animation
from kivy.graphics import (
    Color,
    Ellipse,
    Line,
    Rectangle,
    RoundedRectangle,
    StencilPop,
    StencilPush,
    StencilUnUse,
    StencilUse,
)
from kivy.uix.image import AsyncImage
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivymd.icon_definitions import md_icons

from app.theme import (
    ACCENT,
    BG,
    ERROR,
    FONT,
    FONT_MEDIUM,
    INK,
    LINE,
    MUTED,
    PIPELINE,
    SCRIM,
    SOFT,
    SURFACE,
    WHITE,
    avatar_color,
    initials,
    pipeline_index,
    status_label,
    status_tone,
    tone_colors,
)


def _radii(radius):
    if isinstance(radius, (list, tuple)):
        values = list(radius)
        if len(values) == 1:
            values = values * 4
        return values[:4]
    return [radius, radius, radius, radius]


class Surface(BoxLayout):
    def __init__(self, radius=16, bg=None, line=True, **kwargs):
        super().__init__(**kwargs)
        self._radius = radius
        self._show_line = line
        with self.canvas.before:
            self._fill = Color(*(bg or SURFACE))
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=_radii(radius))
        with self.canvas.after:
            self._line_color = Color(*(LINE if line else (0, 0, 0, 0)))
            self._line = Line(width=1)
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_args):
        radii = _radii(self._radius)
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._rect.radius = radii
        if self.width < 2 or self.height < 2 or not self._show_line:
            self._line.rounded_rectangle = (0, 0, 0, 0, 0)
            return
        self._line.rounded_rectangle = (self.x, self.y, self.width, self.height, radii[0])

    def set_bg(self, color):
        self._fill.rgba = color

    def set_line(self, color):
        self._show_line = True
        self._line_color.rgba = color
        self._sync()


class Pressable(ButtonBehavior, Surface):
    def __init__(self, on_tap=None, **kwargs):
        self._tap = on_tap
        super().__init__(**kwargs)

    def on_press(self):
        if self.disabled:
            return
        Animation.cancel_all(self)
        Animation(opacity=0.7, d=0.07, t="out_quad").start(self)

    def on_release(self):
        Animation.cancel_all(self)
        Animation(opacity=1, d=0.12, t="out_quad").start(self)
        if not self.disabled and self._tap:
            self._tap()


def spring():
    return Widget(size_hint=(1, 1))


def gap(height):
    return Widget(size_hint_y=None, height=dp(height))


def vstack(*widgets, spacing=12, padding=(0, 0, 0, 0)):
    box = BoxLayout(
        orientation="vertical",
        size_hint_y=None,
        spacing=dp(spacing),
        padding=[dp(item) for item in padding],
    )
    box.bind(minimum_height=box.setter("height"))
    for widget in widgets:
        box.add_widget(widget)
    return box


def hstack(*widgets, spacing=8, height=52):
    box = BoxLayout(size_hint_y=None, height=dp(height), spacing=dp(spacing))
    for widget in widgets:
        box.add_widget(widget)
    return box


def _fit_label(label, width):
    if width < 2:
        return
    label.text_size = (width, None)
    label.texture_update()
    label.height = max(label.texture_size[1], label.font_size + dp(4))


def body(text, size=15, color=None, bold=False, align="left", medium=False):
    label = Label(
        text="" if text is None else str(text),
        font_name=FONT_MEDIUM if medium else FONT,
        font_size=dp(size),
        bold=bold,
        color=color or INK,
        halign=align,
        valign="top",
        size_hint_y=None,
        markup=False,
    )
    label.bind(width=lambda instance, width: _fit_label(instance, width))
    label.height = dp(size + 8)
    return label


def line(text, size=15, color=None, bold=False, align="left", medium=False):
    label = Label(
        text="" if text is None else str(text),
        font_name=FONT_MEDIUM if medium else FONT,
        font_size=dp(size),
        bold=bold,
        color=color or INK,
        halign=align,
        valign="middle",
        size_hint_y=None,
        height=dp(max(size + 8, 18)),
        shorten=True,
        shorten_from="right",
        markup=False,
    )
    label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
    return label


def fill_line(text, size=15, color=None, bold=False, align="center", medium=False):
    label = Label(
        text="" if text is None else str(text),
        font_name=FONT_MEDIUM if medium else FONT,
        font_size=dp(size),
        bold=bold,
        color=color or INK,
        halign=align,
        valign="middle",
        size_hint=(1, 1),
        shorten=True,
        shorten_from="right",
        markup=False,
    )
    label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
    return label


def icon_widget(name, size=22, color=None):
    glyph = md_icons.get(name) or md_icons.get("circle-small", "")
    label = Label(
        text=glyph,
        font_name="Icons",
        font_size=dp(size),
        color=color or INK,
        halign="center",
        valign="middle",
        size_hint_y=None,
        height=dp(size + 6),
    )
    label.bind(size=lambda instance, value: setattr(instance, "text_size", value))
    return label


class IconButton(Pressable):
    def __init__(self, icon, on_tap=None, color=None, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (dp(40), dp(40)))
        super().__init__(on_tap=on_tap, radius=20, bg=(0, 0, 0, 0), line=False, **kwargs)
        self.add_widget(icon_widget(icon, 22, color or INK))


class PrimaryButton(Pressable):
    def __init__(self, text, on_tap=None, accent=False, fill=None, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(52))
        color = fill or (ACCENT if accent else INK)
        super().__init__(on_tap=on_tap, radius=14, bg=color, line=False, **kwargs)
        self.add_widget(fill_line(text, 15, WHITE, bold=True))


class SecondaryButton(Pressable):
    def __init__(self, text, on_tap=None, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(52))
        super().__init__(on_tap=on_tap, radius=14, bg=SURFACE, line=True, **kwargs)
        self.add_widget(fill_line(text, 15, INK, bold=True))


class GhostButton(Pressable):
    def __init__(self, text, on_tap=None, color=None, **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(44))
        super().__init__(on_tap=on_tap, radius=12, bg=(0, 0, 0, 0), line=False, **kwargs)
        self.add_widget(fill_line(text, 14, color or INK, medium=True))


class TextField(Surface):
    def __init__(self, hint, password=False, text="", **kwargs):
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(56))
        super().__init__(radius=14, bg=SURFACE, line=True, padding=(dp(16), dp(4)), **kwargs)
        self.input = TextInput(
            text=text,
            hint_text=hint,
            password=password,
            multiline=False,
            font_name=FONT,
            font_size=dp(16),
            background_normal="",
            background_active="",
            background_color=(0, 0, 0, 0),
            foreground_color=INK,
            hint_text_color=MUTED,
            cursor_color=INK,
            selection_color=(ACCENT[0], ACCENT[1], ACCENT[2], 0.35),
            padding=(0, dp(14)),
            write_tab=False,
            size_hint_y=1,
        )
        self.input.bind(focus=self._focus)
        self.add_widget(self.input)

    def _focus(self, _instance, value):
        self.set_line(ACCENT if value else LINE)

    @property
    def text(self):
        return self.input.text

    @text.setter
    def text(self, value):
        self.input.text = "" if value is None else str(value)


class SearchField(TextField):
    def __init__(self, hint="Поиск", text="", **kwargs):
        super().__init__(hint, text=text, **kwargs)
        mark = icon_widget("magnify", 20, MUTED)
        mark.size_hint_x = None
        mark.width = dp(28)
        self.add_widget(mark, index=len(self.children))


class Avatar(Label):
    def __init__(self, name, size=44, square=False, **kwargs):
        side = dp(size)
        super().__init__(
            text=initials(name),
            font_name=FONT,
            font_size=dp(size * 0.34),
            bold=True,
            color=WHITE,
            halign="center",
            valign="middle",
            size_hint=(None, None),
            size=(side, side),
            **kwargs,
        )
        self._square = square
        with self.canvas.before:
            Color(*avatar_color(name))
            if square:
                self._shape = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14), dp(14), dp(14), dp(14)])
            else:
                self._shape = Ellipse(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)
        self._sync()

    def _sync(self, *_args):
        self._shape.pos = self.pos
        self._shape.size = self.size
        self.text_size = self.size


class StatusBadge(Surface):
    def __init__(self, code, **kwargs):
        background, foreground = tone_colors(status_tone(code))
        super().__init__(
            size_hint=(None, None),
            height=dp(26),
            radius=13,
            bg=background,
            line=False,
            padding=(dp(10), 0),
            **kwargs,
        )
        caption = line(status_label(code), 11, foreground, bold=True, align="center")
        caption.texture_update()
        caption.size_hint_x = None
        caption.width = max(caption.texture_size[0] + dp(4), dp(24))
        self.width = caption.width + dp(20)
        self.add_widget(caption)


class SectionHeader(BoxLayout):
    def __init__(self, title, action=None, on_action=None, **kwargs):
        super().__init__(size_hint_y=None, height=dp(28), spacing=dp(8), **kwargs)
        self.add_widget(line(title.upper(), 11, MUTED, medium=True))
        if action and on_action:
            link = GhostButton(action, on_action, color=ACCENT)
            link.size_hint_x = None
            link.width = dp(120)
            link.height = dp(28)
            self.add_widget(link)


class Hairline(Widget):
    def __init__(self, **kwargs):
        super().__init__(size_hint_y=None, height=dp(1), **kwargs)
        with self.canvas:
            Color(*LINE)
            self._rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_args):
        self._rect.pos = self.pos
        self._rect.size = self.size


def info_row(label, value):
    row = BoxLayout(size_hint_y=None, height=dp(28), spacing=dp(12))
    row.add_widget(line(label, 13, MUTED))
    row.add_widget(line(value or "—", 14, INK, align="right", medium=True))
    return row


class MetricTile(Surface):
    def __init__(self, label, value, **kwargs):
        super().__init__(orientation="vertical", padding=(dp(14), dp(12)), radius=18, size_hint_y=None, height=dp(92), **kwargs)
        self.add_widget(line(label, 12, MUTED))
        self.add_widget(spring())
        self.add_widget(line(str(value), 22, INK, bold=True))


class ServiceCard(Pressable):
    def __init__(self, name, meta, price, on_tap=None, selected=False, **kwargs):
        super().__init__(on_tap=on_tap, padding=dp(12), spacing=dp(12), radius=18, size_hint_y=None, height=dp(104), **kwargs)
        if selected:
            self.set_line(ACCENT)
        self.add_widget(Avatar(name, 56, square=True))
        column = BoxLayout(orientation="vertical", spacing=dp(2))
        column.add_widget(line(name, 16, INK, bold=True))
        column.add_widget(line(meta, 13, MUTED))
        column.add_widget(spring())
        column.add_widget(line(price, 14, ACCENT, bold=True))
        self.add_widget(column)


class BookingCard(Pressable):
    def __init__(self, day, month, title, meta, status, on_tap=None, **kwargs):
        super().__init__(on_tap=on_tap, padding=dp(12), spacing=dp(12), radius=18, size_hint_y=None, height=dp(104), **kwargs)
        stamp = Surface(orientation="vertical", size_hint=(None, None), size=(dp(58), dp(72)), radius=14, bg=SOFT, line=False, padding=(dp(4), dp(6)))
        stamp.add_widget(spring())
        stamp.add_widget(line(month, 11, MUTED, align="center"))
        stamp.add_widget(line(str(day), 22, INK, bold=True, align="center"))
        stamp.add_widget(spring())
        self.add_widget(stamp)
        column = BoxLayout(orientation="vertical", spacing=dp(2))
        column.add_widget(line(title, 16, INK, bold=True))
        column.add_widget(line(meta, 13, MUTED))
        badge_row = BoxLayout(size_hint_y=None, height=dp(26))
        badge_row.add_widget(StatusBadge(status))
        badge_row.add_widget(spring())
        column.add_widget(badge_row)
        column.add_widget(spring())
        self.add_widget(column)


class OrderCard(Pressable):
    def __init__(self, number, title, meta, price, status, on_tap=None, **kwargs):
        super().__init__(
            on_tap=on_tap,
            orientation="vertical",
            padding=dp(14),
            spacing=dp(8),
            radius=18,
            size_hint_y=None,
            height=dp(188),
            **kwargs,
        )
        head = BoxLayout(size_hint_y=None, height=dp(26), spacing=dp(8))
        head.add_widget(line(number, 12, MUTED, medium=True))
        head.add_widget(spring())
        head.add_widget(StatusBadge(status))
        self.add_widget(head)
        self.add_widget(line(title, 17, INK, bold=True))
        self.add_widget(line(meta, 13, MUTED))
        self.add_widget(Pipeline(status))
        self.add_widget(line(price, 15, INK, bold=True))


class ClientCard(Pressable):
    def __init__(self, name, contact, meta, on_tap=None, **kwargs):
        super().__init__(on_tap=on_tap, padding=(dp(12), dp(10)), spacing=dp(12), radius=18, size_hint_y=None, height=dp(84), **kwargs)
        self.add_widget(Avatar(name, 48))
        column = BoxLayout(orientation="vertical", spacing=dp(2))
        column.add_widget(line(name, 16, INK, bold=True))
        column.add_widget(line(contact or "Контакт не указан", 13, MUTED))
        column.add_widget(line(meta, 12, ACCENT, medium=True))
        column.add_widget(spring())
        self.add_widget(column)


class EmployeeAvatar(Avatar):
    pass


class Pipeline(BoxLayout):
    def __init__(self, status, **kwargs):
        super().__init__(size_hint_y=None, height=dp(36), spacing=dp(4), **kwargs)
        if status == "CANCELLED":
            self.add_widget(line("Запись отменена", 12, ERROR, medium=True))
            return
        current = pipeline_index(status)
        for index, (_code, label) in enumerate(PIPELINE):
            done = current >= 0 and index <= current
            active = index == current
            column = BoxLayout(orientation="vertical", spacing=dp(4))
            dot = Surface(
                size_hint=(None, None),
                size=(dp(8), dp(8)),
                radius=4,
                bg=ACCENT if active else (INK if done else LINE),
                line=False,
            )
            holder = BoxLayout(size_hint_y=None, height=dp(10))
            holder.add_widget(spring())
            holder.add_widget(dot)
            holder.add_widget(spring())
            column.add_widget(holder)
            column.add_widget(line(label, 9, INK if active else MUTED, bold=active, align="center"))
            self.add_widget(column)


class Stepper(BoxLayout):
    def __init__(self, index, **kwargs):
        super().__init__(size_hint_y=None, height=dp(42), spacing=dp(6), **kwargs)
        labels = ("Услуга", "Место", "Дата", "Время", "Готово")
        for step, label in enumerate(labels):
            column = BoxLayout(orientation="vertical", spacing=dp(6))
            bar = Surface(
                size_hint_y=None,
                height=dp(3),
                radius=2,
                bg=ACCENT if step <= index else LINE,
                line=False,
            )
            column.add_widget(bar)
            column.add_widget(line(label, 10, INK if step == index else MUTED, bold=step == index, align="center"))
            self.add_widget(column)


class CalendarDay(Pressable):
    def __init__(self, weekday, number, on_tap=None, enabled=True, selected=False, marked=False, **kwargs):
        background = INK if selected else SURFACE
        super().__init__(
            on_tap=on_tap if enabled else None,
            orientation="vertical",
            radius=14,
            bg=background,
            line=not selected,
            size_hint_y=None,
            height=dp(62),
            padding=(0, dp(6)),
            **kwargs,
        )
        self.disabled = not enabled
        self.opacity = 1 if enabled or selected else 0.45
        week_color = get_soft_week(selected)
        self.add_widget(line(weekday, 10, week_color, align="center"))
        self.add_widget(line(str(number), 18, WHITE if selected else INK, bold=True, align="center"))
        if marked and not selected:
            dot = Surface(size_hint=(None, None), size=(dp(5), dp(5)), radius=3, bg=ACCENT, line=False)
            holder = BoxLayout(size_hint_y=None, height=dp(8))
            holder.add_widget(spring())
            holder.add_widget(dot)
            holder.add_widget(spring())
            self.add_widget(holder)


def get_soft_week(selected):
    return get_color_soft() if selected else MUTED


def get_color_soft():
    return (0.93, 0.86, 0.78, 1)


class TimeSlot(Pressable):
    def __init__(self, label, on_tap=None, **kwargs):
        super().__init__(on_tap=on_tap, radius=12, size_hint_y=None, height=dp(46), **kwargs)
        self.add_widget(fill_line(label, 14, INK, bold=True))


class Chip(Pressable):
    def __init__(self, text, on_tap=None, selected=False, **kwargs):
        super().__init__(
            on_tap=on_tap,
            radius=16,
            bg=INK if selected else SURFACE,
            line=not selected,
            size_hint_y=None,
            height=dp(36),
            padding=(dp(12), 0),
            **kwargs,
        )
        self.add_widget(fill_line(text, 13, WHITE if selected else INK, medium=True))


class QuickAction(Pressable):
    def __init__(self, icon, text, on_tap=None, **kwargs):
        super().__init__(on_tap=on_tap, orientation="vertical", padding=(dp(10), dp(12)), radius=16, size_hint_y=None, height=dp(86), **kwargs)
        self.add_widget(icon_widget(icon, 20, ACCENT))
        self.add_widget(line(text, 13, INK, medium=True, align="center"))


class EmptyState(BoxLayout):
    def __init__(self, title, message, action=None, on_action=None, icon="image-outline", **kwargs):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(8), padding=(dp(8), dp(28)), **kwargs)
        self.bind(minimum_height=self.setter("height"))
        mark = icon_widget(icon, 28, ACCENT)
        self.add_widget(mark)
        self.add_widget(body(title, 22, INK, bold=True))
        self.add_widget(body(message, 14, MUTED))
        if action and on_action:
            self.add_widget(gap(8))
            self.add_widget(PrimaryButton(action, on_action, accent=True))


class ErrorState(EmptyState):
    def __init__(self, message, on_retry=None, **kwargs):
        super().__init__("Не удалось загрузить", message, "Повторить" if on_retry else None, on_retry, icon="alert-circle-outline", **kwargs)


class LoadingState(BoxLayout):
    def __init__(self, text="Обновляем данные", **kwargs):
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(72), spacing=dp(8), **kwargs)
        self.add_widget(line(text, 13, MUTED, medium=True))


class Hero(FloatLayout):
    def __init__(self, kicker, title, subtitle="", source="", on_tap=None, height=248, **kwargs):
        super().__init__(size_hint_y=None, height=dp(height), **kwargs)
        self._tap = on_tap
        self._down = (0, 0)
        self._radius = dp(22)
        with self.canvas.before:
            StencilPush()
            self._mask = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._radius] * 4)
            StencilUse()
            Color(*INK)
            self._plate = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._geom, size=self._geom)
        if source:
            self.add_widget(AsyncImage(source=source, fit_mode="cover", size_hint=(1, 1)))
            shade = Widget(size_hint=(1, None), height=dp(132), pos_hint={"x": 0, "y": 0})
            with shade.canvas:
                Color(*SCRIM)
                shade._rect = Rectangle(pos=shade.pos, size=shade.size)
            shade.bind(
                pos=lambda widget, value: setattr(widget._rect, "pos", value),
                size=lambda widget, value: setattr(widget._rect, "size", value),
            )
            self.add_widget(shade)
        block = BoxLayout(
            orientation="vertical",
            size_hint=(1, None),
            height=dp(118),
            pos_hint={"x": 0, "y": 0},
            padding=(dp(18), dp(8), dp(18), dp(16)),
            spacing=dp(2),
        )
        block.add_widget(line(kicker, 12, ACCENT, medium=True))
        block.add_widget(line(title, 24, WHITE, bold=True))
        if subtitle:
            block.add_widget(line(subtitle, 13, (1, 1, 1, 0.86)))
        self.add_widget(block)
        with self.canvas.after:
            StencilUnUse()
            StencilPop()

    def _geom(self, *_args):
        self._mask.pos = self.pos
        self._mask.size = self.size
        self._mask.radius = [self._radius] * 4
        self._plate.pos = self.pos
        self._plate.size = self.size

    def on_touch_down(self, touch):
        if self._tap and self.collide_point(*touch.pos):
            self._down = touch.pos
            touch.ud["hero"] = self
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        if touch.ud.get("hero") is self and self._tap and self.collide_point(*touch.pos):
            if abs(touch.x - self._down[0]) < dp(12) and abs(touch.y - self._down[1]) < dp(12):
                self._tap()
        return super().on_touch_up(touch)


class PhotoTile(ButtonBehavior, FloatLayout):
    def __init__(self, source, on_tap=None, favorite=False, on_favorite=None, **kwargs):
        super().__init__(size_hint_y=None, height=dp(168), **kwargs)
        self._tap = on_tap
        self._radius = dp(16)
        with self.canvas.before:
            StencilPush()
            self._mask = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._radius] * 4)
            StencilUse()
            Color(*SOFT)
            self._plate = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._geom, size=self._geom)
        if source:
            self.add_widget(AsyncImage(source=source, fit_mode="cover", size_hint=(1, 1)))
        with self.canvas.after:
            StencilUnUse()
            StencilPop()
        if on_favorite:
            heart = IconButton("heart" if favorite else "heart-outline", on_favorite, WHITE)
            heart.pos_hint = {"right": 0.98, "top": 0.96}
            heart.set_bg((0.14, 0.13, 0.12, 0.45))
            self.add_widget(heart)

    def _geom(self, *_args):
        self._mask.pos = self.pos
        self._mask.size = self.size
        self._mask.radius = [self._radius] * 4
        self._plate.pos = self.pos
        self._plate.size = self.size

    def on_release(self):
        if self._tap:
            self._tap()


class PhotoGrid(GridLayout):
    def __init__(self, tiles, **kwargs):
        super().__init__(cols=2, spacing=dp(8), size_hint_y=None, row_force_default=True, row_default_height=dp(168), **kwargs)
        for tile in tiles:
            self.add_widget(tile)
        rows = (len(tiles) + 1) // 2
        self.height = rows * dp(168) + max(0, rows - 1) * dp(8) if rows else 0


class BarChart(BoxLayout):
    def __init__(self, rows, **kwargs):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(10), **kwargs)
        self.bind(minimum_height=self.setter("height"))
        peak = max((value for _label, value in rows), default=0) or 1
        if not rows:
            self.add_widget(body("За этот период цифр ещё нет", 14, MUTED))
            return
        for label, value in rows:
            self.add_widget(line(label, 13, MUTED))
            track = BoxLayout(size_hint_y=None, height=dp(8), spacing=0)
            ratio = max(0.04, min(1, value / peak)) if value else 0.04
            track.add_widget(Surface(size_hint_x=ratio, radius=4, bg=ACCENT if value else LINE, line=False))
            if ratio < 1:
                track.add_widget(Widget(size_hint_x=1 - ratio))
            self.add_widget(track)


class Wordmark(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(size_hint_y=None, height=dp(72), spacing=dp(14), **kwargs)
        mark = Surface(size_hint=(None, None), size=(dp(56), dp(56)), radius=16, bg=INK, line=False)
        mark.add_widget(fill_line("С", 22, WHITE, bold=True))
        self.add_widget(mark)
        column = BoxLayout(orientation="vertical", spacing=0)
        column.add_widget(spring())
        column.add_widget(line("Свет", 26, INK, bold=True))
        column.add_widget(line("фотостудия", 13, MUTED, medium=True))
        column.add_widget(spring())
        self.add_widget(column)


class NavBar(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(size_hint_y=None, height=0, padding=(dp(6), dp(6), dp(6), dp(8)), spacing=dp(2), **kwargs)
        with self.canvas.before:
            Color(*SURFACE)
            self._rect = Rectangle(pos=self.pos, size=self.size)
            Color(*LINE)
            self._line = Rectangle(pos=self.pos, size=(self.width, dp(1)))
        self.bind(pos=self._sync, size=self._sync)

    def _sync(self, *_args):
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._line.pos = (self.x, self.top - dp(1))
        self._line.size = (self.width, dp(1))


class NavItem(Pressable):
    def __init__(self, text, icon, active, on_tap, **kwargs):
        super().__init__(
            on_tap=on_tap,
            orientation="vertical",
            radius=14,
            bg=SOFT if active else (0, 0, 0, 0),
            line=False,
            padding=(0, dp(6), 0, dp(2)),
            spacing=0,
            **kwargs,
        )
        color = INK if active else MUTED
        self.add_widget(spring())
        self.add_widget(icon_widget(icon, 22, ACCENT if active else MUTED))
        self.add_widget(line(text, 10, color, bold=active, align="center"))
        self.add_widget(spring())


class Stars(BoxLayout):
    def __init__(self, value=5, on_change=None, **kwargs):
        super().__init__(size_hint_y=None, height=dp(48), spacing=dp(4), **kwargs)
        self.value = value
        self._on_change = on_change
        self.redraw()

    def redraw(self):
        self.clear_widgets()
        for number in range(1, 6):
            icon = "star" if number <= self.value else "star-outline"
            color = ACCENT if number <= self.value else LINE
            self.add_widget(IconButton(icon, lambda number=number: self.pick(number), color))
        self.add_widget(spring())

    def pick(self, value):
        self.value = value
        self.redraw()
        if self._on_change:
            self._on_change(value)


def grid(widgets, columns, row_height, spacing=8):
    layout = GridLayout(
        cols=columns,
        spacing=dp(spacing),
        size_hint_y=None,
        row_force_default=True,
        row_default_height=dp(row_height),
    )
    for widget in widgets:
        layout.add_widget(widget)
    rows = (len(widgets) + columns - 1) // columns if widgets else 0
    layout.height = rows * dp(row_height) + max(0, rows - 1) * dp(spacing) if rows else 0
    return layout


def ask(title, message, confirm, on_confirm, danger=False):
    view = ModalView(size_hint=(None, None), size=(dp(340), dp(248)), auto_dismiss=True, background_color=(0.14, 0.13, 0.12, 0.28))
    card = Surface(orientation="vertical", padding=dp(20), spacing=dp(10), radius=22, line=False, size_hint=(1, 1))
    card.add_widget(body(title, 20, INK, bold=True))
    card.add_widget(body(message, 14, MUTED))
    card.add_widget(spring())

    def accept(*_args):
        view.dismiss()
        on_confirm()

    card.add_widget(
        hstack(
            SecondaryButton("Назад", view.dismiss),
            PrimaryButton(confirm, accept, fill=ERROR if danger else INK),
            spacing=8,
            height=48,
        )
    )
    view.add_widget(card)
    view.open()
    return view


def sheet(title, widgets, height=460):
    view = ModalView(
        size_hint=(1, None),
        height=dp(height),
        auto_dismiss=True,
        anchor_y="bottom",
        background_color=(0.14, 0.13, 0.12, 0.28),
    )
    card = Surface(
        orientation="vertical",
        padding=(dp(20), dp(12), dp(20), dp(24)),
        spacing=dp(12),
        radius=[dp(22), dp(22), 0, 0],
        line=False,
        size_hint=(1, 1),
    )
    handle = Surface(size_hint=(None, None), size=(dp(42), dp(4)), radius=2, bg=LINE, line=False, pos_hint={"center_x": 0.5})
    holder = BoxLayout(size_hint_y=None, height=dp(12))
    holder.add_widget(spring())
    holder.add_widget(handle)
    holder.add_widget(spring())
    card.add_widget(holder)
    card.add_widget(body(title, 22, INK, bold=True))
    for widget in widgets:
        card.add_widget(widget)
    view.add_widget(card)
    view.open()
    return view


def page_bg():
    return BG
