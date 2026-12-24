import flet as ft
from re import search
from pathlib import Path
import asyncio
import logging
from backend import *


log_file = Path(__file__).parent / "app.log"
logging.basicConfig(
    level=logging.INFO,  # Пишем события уровня INFO и выше (WARNING, ERROR)
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),  # Запись в файл
        logging.StreamHandler(),  # Дублирование в консоль при разработке
    ],
)
logger = logging.getLogger("ControlApp")

@ft.control
class ControlApp(ft.Column):
    def init(self):
        self.expand = True
        self.spacing = 20

        # Поле ввода
        self.url_input = ft.TextField(
            hint_text="Вставьте или введите адрес (например, example.com)",
            prefix_icon=ft.Icons.LINK,
            border_radius=ft.OutlineInputBorder(border_radius=10),
            expand=True,
            dense=True,
            on_submit=self.add_link_event,
        )

        # Счётчик записей в шапке
        self.counter_badge = ft.Container(
            content=ft.Text("0 ссылок", size=12, weight=ft.FontWeight.W_500),
            bgcolor=ft.Colors.SECONDARY_CONTAINER,
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            border_radius=20,
        )

        # Таблица
        self.table = ft.DataTable(
            expand=True,
            heading_row_height=46,
            data_row_min_height=48,
            column_spacing=24,
            heading_row_color=ft.Colors.SURFACE_CONTAINER_HIGHEST,
            divider_thickness=0.5,
            columns=[
                ft.DataColumn(
                    label=ft.Text("№", weight=ft.FontWeight.BOLD, color=ft.Colors.ON_SURFACE_VARIANT),
                    numeric=True,
                ),
                ft.DataColumn(
                    label=ft.Text("Ссылка", weight=ft.FontWeight.BOLD, color=ft.Colors.ON_SURFACE_VARIANT),
                    expand=True,
                ),
                ft.DataColumn(
                    label=ft.Text("Действия", weight=ft.FontWeight.BOLD, color=ft.Colors.ON_SURFACE_VARIANT),
                ),
            ],
            rows=[],
        )

        # Пустое состояние (показывается, если строк нет)
        self.empty_state = ft.Container(
            visible=False,
            alignment=ft.Alignment.CENTER,
            padding=40,
            content=ft.Column(
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=8,
                controls=[
                    ft.Icon(ft.Icons.LINK_OFF, size=40, color=ft.Colors.OUTLINE),
                    ft.Text("Список ссылок пуст", size=16, weight=ft.FontWeight.W_500),
                    ft.Text("Добавьте первую ссылку через поле выше", size=13, color=ft.Colors.OUTLINE),
                ],
            ),
        )

        # Начальные данные
        self.urls: list[str] = get_hosts()

        # Сборка интерфейса
        self.controls = [
            # Верхняя панель (Заголовок + переключатель темы)
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[
                    ft.Row(
                        spacing=12,
                        controls=[
                            ft.Icon(ft.Icons.BOOKMARKS_ROUNDED, color=ft.Colors.PRIMARY, size=28),
                            ft.Text("Редактор ссылок", size=22, weight=ft.FontWeight.BOLD),
                            self.counter_badge,
                        ],
                    ),
                    ft.IconButton(
                        icon=ft.Icons.LIGHT_MODE_OUTLINED,
                        tooltip="Переключить тему",
                        on_click=self.toggle_theme,
                    ),
                ],
            ),
            # Карточка добавления новой ссылки
            ft.Container(
                padding=16,
                border_radius=12,
                bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                content=ft.Row(
                    spacing=12,
                    controls=[
                        self.url_input,
                        ft.FilledButton(
                            "Добавить",
                            icon=ft.Icons.ADD,
                            height=42,
                            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10)),
                            on_click=self.add_link_event,
                        ),
                    ],
                ),
            ),
            # Карточка с таблицей
            ft.Container(
                expand=True,
                border_radius=12,
                clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                content=ft.Column(
                    expand=True,
                    scroll=ft.ScrollMode.AUTO,
                    controls=[
                        ft.Row(controls=[self.table], expand=True),
                        self.empty_state,
                    ],
                ),
            ),
        ]
        logger.info("Инициализация")
        self.refresh_table()

    def show_error_dialog(self, error_msg: str, fix_suggestion: str, on_yes=None):
        """Открывает диалоговое окно с описанием ошибки, предложением исправления и кнопками Да / Нет."""

        def handle_no(e):
            self.page.pop_dialog()

        def handle_yes(e):
            self.page.pop_dialog()
            if on_yes:
                on_yes()

        dialog = ft.AlertDialog(
            modal=True,
            icon=ft.Icon(ft.Icons.ERROR_OUTLINE_ROUNDED, color=ft.Colors.ERROR, size=32),
            title=ft.Text("Ошибка", weight=ft.FontWeight.BOLD),
            content=ft.Column(
                tight=True,
                spacing=10,
                width=380,
                controls=[
                    ft.Text(error_msg, size=14),
                    ft.Container(
                        padding=10,
                        border_radius=8,
                        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                        content=ft.Row(
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                            controls=[
                                ft.Icon(ft.Icons.LIGHTBULB_OUTLINE, size=18, color=ft.Colors.PRIMARY),
                                ft.Text(fix_suggestion, size=13, expand=True),
                            ],
                        ),
                    ),
                ],
            ),
            actions=[
                ft.TextButton("Нет", on_click=handle_no),
                ft.FilledButton("Да", on_click=handle_yes),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self.page.show_dialog(dialog)

    def toggle_theme(self, e):
        if self.page.theme_mode == ft.ThemeMode.DARK:
            self.page.theme_mode = ft.ThemeMode.LIGHT
            e.control.icon = ft.Icons.DARK_MODE_OUTLINED
        else:
            self.page.theme_mode = ft.ThemeMode.DARK
            e.control.icon = ft.Icons.LIGHT_MODE_OUTLINED
        self.page.update()

    def add_link_event(self, e):
        url = self.url_input.value.strip()

        # 1. Проверка на пустое поле
        if not url:
            self.url_input.error = "Введите ссылку"
            self.url_input.update()
            self.show_error_dialog(
                error_msg="Поле ввода ссылки не заполнено.",
                fix_suggestion="Перейти к полю ввода и вставить пример (example.com)?",
                on_yes=lambda: self._apply_fix("example.com"),
            )
            return

        self.url_input.error = None

        # Проверка домена: в основной части допустимы буквы, цифры и дефисы, а в зоне после последней точки — только буквы
        con = search(
            r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}",
            url,
        )
        host = con.group(0).lower() if con else None

        # 2. Проверка корректности домена
        if not host:
            self.url_input.error = "Некорректная ссылка"
            self.url_input.update()
            cleaned = url.replace(" ", "").lower()
            suggestion_text = (
                f"Исправить формат на «{cleaned}.com» и повторить?"
                if cleaned and "." not in cleaned
                else "Очистить поле ввода и попробовать ввести адрес заново?"
            )
            self.show_error_dialog(
                error_msg=f"Не удалось распознать корректный домен в строке «{url}».",
                fix_suggestion=suggestion_text,
                on_yes=lambda: self._apply_fix(f"{cleaned}.com" if cleaned and "." not in cleaned else ""),
            )
            return

        # 3. Проверка на дубликат
        if not is_unique(host):
            self.url_input.error = "Данная ссылка уже существует"
            self.url_input.update()
            self.show_error_dialog(
                error_msg=f"Домен «{host}» уже есть в вашем списке.",
                fix_suggestion="Очистить поле ввода, чтобы ввести другой адрес?",
                on_yes=lambda: self._apply_fix(""),
            )
            return

        # 4. Сохранение с перехватом системных ошибок (например, нет прав администратора для файла hosts)
        try:
            add_host(host, is_admin=is_admin())
            self.urls.append(host)
            self.url_input.value = ""
            self.refresh_table()
            logger.info(f"Добавлена ссылка: {url}")
            self.update()
        except Exception as err:
            self.show_error_dialog(
                error_msg=f"Не удалось сохранить ссылку «{host}»: {err}",
                fix_suggestion="Попробовать повторить запись ещё раз?",
                on_yes=lambda: self.add_link_event(None),
            )
            logger.warning("Не удалось сохранить ссылку «{host}»: {err}")

    def _apply_fix(self, new_value: str):
        """Применяет предложенное исправление при нажатии кнопки 'Да'."""
        self.url_input.value = new_value
        self.url_input.error = None
        self.url_input.focus()
        self.url_input.update()

    async def copy_link(self, url: str):
        for attempt in range(3):
            try:
                await ft.Clipboard().set(url)
                logger.info(f"Скопирована ссылка: {url}")
                self.page.show_dialog(
                    ft.SnackBar(content=ft.Text(f"Скопировано: {url}"), duration=2000)
                )
                return
            except Exception as ex:
                logger.warning(f"Попытка {attempt + 1}: буфер обмена занят ({ex})")
                await asyncio.sleep(0.1)

            # Запишет в файл полную трассировку ошибки (Traceback)
        logger.exception(f"Не удалось скопировать ссылку {url} после 3 попыток")

    def delete_link(self, index: int):
        target_url = self.urls[index]
        try:
            delete_host(url=target_url, is_admin=is_admin())
            self.urls.pop(index)
            self.refresh_table()
            self.update()
            logger.info(f"Удалена ссылка: {target_url}")
        except Exception as err:
            self.show_error_dialog(
                error_msg=f"Ошибка при удалении «{target_url}»: {err}",
                fix_suggestion="Повторить попытку удаления?",
                on_yes=lambda: self.delete_link(index),
            )
            logger.warning("Ошибка при удалении «{target_url}»: {err}")

    def refresh_table(self):
        self.table.rows.clear()
        count = len(self.urls)

        # Обновляем счётчик и видимость заглушки
        self.counter_badge.content.value = f"Всего: {count}"
        self.table.visible = count > 0
        self.empty_state.visible = count == 0

        for idx, url in enumerate(self.urls):
            self.table.rows.append(
                ft.DataRow(
                    cells=[
                        ft.DataCell(ft.Text(str(idx + 1), color=ft.Colors.OUTLINE)),
                        ft.DataCell(
                            ft.TextButton(
                                content=ft.Text(
                                    url,
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                url=f"https://{url}",
                                tooltip=f"Открыть {url}",
                            )
                        ),
                        ft.DataCell(
                            ft.Row(
                                spacing=4,
                                tight=True,
                                controls=[
                                    ft.IconButton(
                                        icon=ft.Icons.COPY_ROUNDED,
                                        icon_size=18,
                                        tooltip="Копировать ссылку",
                                        on_click=lambda e, u=url: self.copy_link(u),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                        icon_size=18,
                                        icon_color=ft.Colors.ERROR,
                                        tooltip="Удалить",
                                        on_click=lambda e, i=idx: self.delete_link(i),
                                    ),
                                ],
                            )
                        ),
                    ]
                )
            )


def main(page: ft.Page):
    icon_path = Path(__file__).parent / "assets" / "icon.ico"
    if icon_path.exists():
        page.window.icon = str(icon_path.resolve())
    find_or_create_hosts()
    page.window.icon = str(icon_path.resolve())
    page.title = "Your Control"
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(color_scheme_seed=ft.Colors.INDIGO)
    page.window.width = 820
    page.window.height = 580
    page.window.min_width = 520
    page.window.min_height = 400
    page.padding = 24

    page.add(ControlApp())


ft.run(main)
