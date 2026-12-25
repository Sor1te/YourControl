import sys
import ctypes
import flet as ft
from re import search
from pathlib import Path
import asyncio
import logging
from backend import *


log_file = Path(__file__).parent / "app.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(log_file, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("ControlApp")


def request_admin_elevation() -> bool:
    """
    Запрашивает права администратора через UAC при старте (Windows).
    Возвращает True, если запуск с правами инициирован (текущий процесс можно закрывать),
    или False, если пользователь отказал в выдаче прав (нажал «Нет» в окне UAC).
    """
    if sys.platform != "win32":
        return False

    try:
        if getattr(sys, "frozen", False):
            # Если программа уже скомпилирована в .exe
            executable = sys.executable
            params = ""
        else:
            # Если запускается как обычный .py скрипт
            executable = sys.executable
            params = f'"{Path(__file__).resolve()}"'

        res = ctypes.windll.shell32.ShellExecuteW(None, "runas", executable, params, None, 1)
        return res > 32
    except Exception as ex:
        logger.warning(f"Пользователь отказался от повышения прав или возникла ошибка UAC: {ex}")
        return False


class ControlApp:
    def __init__(self, page: ft.Page, admin_denied: bool = False):
        self.page = page
        self.admin_denied = admin_denied
        self.has_admin = is_admin()

        self.admin_badge = ft.Container(
            padding=ft.Padding.symmetric(horizontal=10, vertical=5),
            border_radius=20,
            bgcolor=ft.Colors.with_opacity(0.15, ft.Colors.GREEN if self.has_admin else ft.Colors.AMBER),
            border=ft.Border.all(
                1, ft.Colors.with_opacity(0.4, ft.Colors.GREEN if self.has_admin else ft.Colors.AMBER)
            ),
            tooltip="Права администратора активны" if self.has_admin else "Запущено без прав администратора",
            content=ft.Row(
                spacing=6,
                tight=True,
                controls=[
                    ft.Icon(
                        ft.Icons.VERIFIED_USER_ROUNDED if self.has_admin else ft.Icons.SHIELD_OUTLINED,
                        size=15,
                        color=ft.Colors.GREEN_400 if self.has_admin else ft.Colors.AMBER_400,
                    ),
                    ft.Text(
                        "Админ" if self.has_admin else "Только чтение",
                        size=12,
                        weight=ft.FontWeight.W_600,
                        color=ft.Colors.GREEN_400 if self.has_admin else ft.Colors.AMBER_400,
                    ),
                ],
            ),
        )

        self.counter_badge = ft.Container(
            content=ft.Text("0 ссылок", size=12, weight=ft.FontWeight.W_600, color=ft.Colors.PRIMARY),
            bgcolor=ft.Colors.with_opacity(0.12, ft.Colors.PRIMARY),
            border=ft.Border.all(1, ft.Colors.with_opacity(0.25, ft.Colors.PRIMARY)),
            padding=ft.Padding.symmetric(horizontal=12, vertical=5),
            border_radius=20,
        )

        self.url_input = ft.TextField(
            hint_text="Введите домен для блокировки (например, example.com)",
            prefix_icon=ft.Icons.LANGUAGE_ROUNDED,
            border_radius=12,
            filled=True,
            bgcolor=ft.Colors.SURFACE,
            border_color=ft.Colors.OUTLINE_VARIANT,
            focused_border_color=ft.Colors.PRIMARY,
            content_padding=ft.Padding.symmetric(horizontal=16, vertical=14),
            expand=True,
            on_submit=self.add_link_event,
        )

        self.add_button = ft.FilledButton(
            "Добавить",
            icon=ft.Icons.ADD_ROUNDED,
            height=48,
            style=ft.ButtonStyle(
                shape=ft.RoundedRectangleBorder(radius=12),
                padding=ft.Padding.symmetric(horizontal=20),
            ),
            on_click=self.add_link_event,
        )

        self.table_header = ft.Container(
            bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
            padding=ft.Padding.symmetric(horizontal=20, vertical=14),
            border=ft.Border.only(bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
            content=ft.Row(
                spacing=16,
                controls=[
                    ft.Container(
                        width=36,
                        content=ft.Text(
                            "#",
                            size=12,
                            weight=ft.FontWeight.W_700,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                    ),
                    ft.Container(
                        expand=True,
                        content=ft.Text(
                            "ДОМЕН / ССЫЛКА",
                            size=12,
                            weight=ft.FontWeight.W_700,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                    ),
                    ft.Container(
                        width=96,
                        alignment=ft.Alignment.CENTER_RIGHT,
                        content=ft.Text(
                            "ДЕЙСТВИЯ",
                            size=12,
                            weight=ft.FontWeight.W_700,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                    ),
                ],
            ),
        )

        self.rows_list = ft.ListView(
            expand=True,
            spacing=0,
            padding=ft.Padding.symmetric(vertical=4),
        )

        self.table_wrapper = ft.Column(
            expand=True,
            spacing=0,
            controls=[
                self.table_header,
                self.rows_list,
            ],
        )

        self.empty_state = ft.Container(
            visible=False,
            expand=True,
            alignment=ft.Alignment.CENTER,
            padding=40,
            content=ft.Column(
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=12,
                controls=[
                    ft.Container(
                        width=72,
                        height=72,
                        border_radius=36,
                        bgcolor=ft.Colors.with_opacity(0.1, ft.Colors.PRIMARY),
                        alignment=ft.Alignment.CENTER,
                        content=ft.Icon(ft.Icons.LINK_OFF_ROUNDED, size=34, color=ft.Colors.PRIMARY),
                    ),
                    ft.Text("Список блокировок пуст", size=17, weight=ft.FontWeight.W_600),
                    ft.Text(
                        "Добавьте первый домен/ссылку через поле ввода выше, для блокировки",
                        size=13,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
            ),
        )

        try:
            self.urls: list[str] = get_hosts()
        except Exception as err:
            logger.warning(f"Не удалось прочитать список hosts при запуске: {err}")
            self.urls = []

        self.root = ft.Column(
            expand=True,
            spacing=18,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Row(
                            spacing=14,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                ft.Container(
                                    width=44,
                                    height=44,
                                    border_radius=12,
                                    bgcolor=ft.Colors.with_opacity(0.15, ft.Colors.PRIMARY),
                                    alignment=ft.Alignment.CENTER,
                                    content=ft.Icon(ft.Icons.SHIELD_ROUNDED, color=ft.Colors.PRIMARY, size=24),
                                ),
                                ft.Column(
                                    spacing=2,
                                    controls=[
                                        ft.Text("Your Control", size=20, weight=ft.FontWeight.BOLD),
                                        ft.Text(
                                            "Блокировщик доменов/сайтов",
                                            size=12,
                                            color=ft.Colors.ON_SURFACE_VARIANT,
                                        ),
                                    ],
                                ),
                            ],
                        ),
                        ft.Row(
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            controls=[
                                self.admin_badge,
                                self.counter_badge,
                                ft.Container(
                                    border_radius=12,
                                    bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                                    content=ft.IconButton(
                                        icon=ft.Icons.LIGHT_MODE_OUTLINED,
                                        icon_size=20,
                                        tooltip="Переключить тему",
                                        on_click=self.toggle_theme,
                                    ),
                                ),
                            ],
                        ),
                    ],
                ),
                ft.Container(
                    padding=16,
                    border_radius=16,
                    bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    shadow=ft.BoxShadow(
                        spread_radius=0,
                        blur_radius=12,
                        color=ft.Colors.with_opacity(0.06, ft.Colors.BLACK),
                        offset=ft.Offset(0, 4),
                    ),
                    content=ft.Row(
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            self.url_input,
                            self.add_button,
                        ],
                    ),
                ),
                ft.Container(
                    expand=True,
                    border_radius=16,
                    bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                    shadow=ft.BoxShadow(
                        spread_radius=0,
                        blur_radius=16,
                        color=ft.Colors.with_opacity(0.08, ft.Colors.BLACK),
                        offset=ft.Offset(0, 6),
                    ),
                    content=ft.Column(
                        expand=True,
                        spacing=0,
                        controls=[
                            self.table_wrapper,
                            self.empty_state,
                        ],
                    ),
                ),
            ],
        )

        logger.info("Инициализация")
        self.refresh_table()

    def check_admin_on_start(self):
        """Показывает предупреждение, если прав администратора нет."""
        self.has_admin = is_admin()
        if not self.has_admin:
            logger.warning("Запуск без прав администратора (отказ пользователя или нехватка привилегий)")
            self.show_admin_warning_dialog()

    def show_admin_warning_dialog(self):
        """Показывает предупреждение, если пользователь отказался выдать права администратора при запуске."""

        def close_dialog(e):
            self.page.pop_dialog()

        def retry_elevation(e):
            if request_admin_elevation():
                sys.exit(0)

        description = (
            "Вы отказались предоставить права администратора при запуске приложения. "
            "Без них программа не сможет изменять системный файл hosts."
            if self.admin_denied
            else "Приложение запущено без прав администратора. "
            "Для редактирования системного файла hosts необходимы повышенные привилегии."
        )

        dialog = ft.AlertDialog(
            modal=True,
            shape=ft.RoundedRectangleBorder(radius=16),
            icon=ft.Icon(ft.Icons.ADMIN_PANEL_SETTINGS_ROUNDED, color=ft.Colors.AMBER, size=40),
            title=ft.Text("Требуются права администратора", weight=ft.FontWeight.BOLD),
            content=ft.Column(
                tight=True,
                spacing=12,
                width=420,
                controls=[
                    ft.Text(description, size=14),
                    ft.Container(
                        padding=12,
                        border_radius=12,
                        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                        content=ft.Row(
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                            controls=[
                                ft.Icon(ft.Icons.INFO_OUTLINE_ROUNDED, size=18, color=ft.Colors.AMBER),
                                ft.Text(
                                    "Нажмите «Запросить снова» и подтвердите окно контроля учётных записей (UAC), "
                                    "либо продолжите работу только в режиме просмотра.",
                                    size=13,
                                    expand=True,
                                ),
                            ],
                        ),
                    ),
                ],
            ),
            actions=[
                ft.TextButton("Продолжить без прав", on_click=close_dialog),
                ft.FilledButton("Запросить снова", icon=ft.Icons.SECURITY_ROUNDED, on_click=retry_elevation),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self.page.show_dialog(dialog)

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
            shape=ft.RoundedRectangleBorder(radius=16),
            icon=ft.Icon(ft.Icons.ERROR_OUTLINE_ROUNDED, color=ft.Colors.ERROR, size=36),
            title=ft.Text("Ошибка ввода", weight=ft.FontWeight.BOLD),
            content=ft.Column(
                tight=True,
                spacing=12,
                width=380,
                controls=[
                    ft.Text(error_msg, size=14),
                    ft.Container(
                        padding=12,
                        border_radius=12,
                        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
                        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
                        content=ft.Row(
                            spacing=10,
                            vertical_alignment=ft.CrossAxisAlignment.START,
                            controls=[
                                ft.Icon(ft.Icons.LIGHTBULB_OUTLINE_ROUNDED, size=18, color=ft.Colors.PRIMARY),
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
        if not is_admin():
            self.show_admin_warning_dialog()
            return

        url = self.url_input.value.strip()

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

        con = search(
            r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}",
            url,
        )
        host = con.group(0).lower() if con else None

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

        if not is_unique(host):
            self.url_input.error = "Данная ссылка уже существует"
            self.url_input.update()
            self.show_error_dialog(
                error_msg=f"Домен «{host}» уже есть в вашем списке.",
                fix_suggestion="Очистить поле ввода, чтобы ввести другой адрес?",
                on_yes=lambda: self._apply_fix(""),
            )
            return

        try:
            add_host(host, is_admin=True)
            self.urls.append(host)
            self.url_input.value = ""
            self.refresh_table()
            logger.info(f"Добавлена ссылка: {url}")
            self.page.update()
        except Exception as err:
            self.show_error_dialog(
                error_msg=f"Не удалось сохранить ссылку «{host}»: {err}",
                fix_suggestion="Попробовать повторить запись ещё раз?",
                on_yes=lambda: self.add_link_event(None),
            )
            logger.warning(f"Не удалось сохранить ссылку «{host}»: {err}")

    def _apply_fix(self, new_value: str):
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
                    ft.SnackBar(
                        behavior=ft.SnackBarBehavior.FLOATING,
                        shape=ft.RoundedRectangleBorder(radius=10),
                        content=ft.Row(
                            spacing=8,
                            controls=[
                                ft.Icon(ft.Icons.CHECK_CIRCLE_ROUNDED, color=ft.Colors.GREEN_400, size=18),
                                ft.Text(f"Скопировано: {url}"),
                            ],
                        ),
                        duration=2000,
                    )
                )
                return
            except Exception as ex:
                logger.warning(f"Попытка {attempt + 1}: буфер обмена занят ({ex})")
                await asyncio.sleep(0.1)

        logger.exception(f"Не удалось скопировать ссылку {url} после 3 попыток")

    def delete_link(self, index: int):
        if not is_admin():
            self.show_admin_warning_dialog()
            return

        target_url = self.urls[index]
        try:
            delete_host(url=target_url, is_admin=True)
            self.urls.pop(index)
            self.refresh_table()
            self.page.update()
            logger.info(f"Удалена ссылка: {target_url}")
        except Exception as err:
            self.show_error_dialog(
                error_msg=f"Ошибка при удалении «{target_url}»: {err}",
                fix_suggestion="Повторить попытку удаления?",
                on_yes=lambda: self.delete_link(index),
            )
            logger.warning(f"Ошибка при удалении «{target_url}»: {err}")

    def _on_row_hover(self, e: ft.ControlEvent):
        e.control.bgcolor = (
            ft.Colors.with_opacity(0.06, ft.Colors.PRIMARY) if e.data == "true" else ft.Colors.TRANSPARENT
        )
        e.control.update()

    def refresh_table(self):
        self.rows_list.controls.clear()
        count = len(self.urls)

        if count % 10 == 1 and count % 100 != 11:
            word = "ссылка"
        elif 2 <= count % 10 <= 4 and not (12 <= count % 100 <= 14):
            word = "ссылки"
        else:
            word = "ссылок"

        self.counter_badge.content.value = f"{count} {word}"
        self.table_wrapper.visible = count > 0
        self.empty_state.visible = count == 0

        for idx, url in enumerate(self.urls):
            is_last = idx == count - 1
            self.rows_list.controls.append(
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=20, vertical=6),
                    border=None if is_last else ft.Border.only(bottom=ft.BorderSide(0.5, ft.Colors.OUTLINE_VARIANT)),
                    animate=ft.Animation(150, ft.AnimationCurve.EASE_OUT),
                    on_hover=self._on_row_hover,
                    content=ft.Row(
                        spacing=16,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[
                            ft.Container(
                                width=36,
                                content=ft.Text(
                                    f"{idx + 1:02d}",
                                    size=13,
                                    weight=ft.FontWeight.W_500,
                                    color=ft.Colors.ON_SURFACE_VARIANT,
                                ),
                            ),
                            ft.Container(
                                expand=True,
                                alignment=ft.Alignment.CENTER_LEFT,
                                content=ft.Row(
                                    spacing=8,
                                    controls=[
                                        ft.Icon(
                                            ft.Icons.PUBLIC_ROUNDED,
                                            size=16,
                                            color=ft.Colors.PRIMARY,
                                        ),
                                        ft.TextButton(
                                            content=ft.Text(
                                                url,
                                                size=14,
                                                weight=ft.FontWeight.W_500,
                                                max_lines=1,
                                                overflow=ft.TextOverflow.ELLIPSIS,
                                            ),
                                            style=ft.ButtonStyle(
                                                padding=ft.Padding.symmetric(horizontal=6, vertical=4),
                                                shape=ft.RoundedRectangleBorder(radius=8),
                                            ),
                                            url=f"https://{url}",
                                            tooltip=f"Открыть https://{url} в браузере",
                                        ),
                                    ],
                                ),
                            ),
                            ft.Row(
                                width=96,
                                alignment=ft.MainAxisAlignment.END,
                                spacing=4,
                                tight=True,
                                controls=[
                                    ft.IconButton(
                                        icon=ft.Icons.CONTENT_COPY_ROUNDED,
                                        icon_size=18,
                                        icon_color=ft.Colors.ON_SURFACE_VARIANT,
                                        tooltip="Копировать домен",
                                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8)),
                                        on_click=lambda e, u=url: self.copy_link(u),
                                    ),
                                    ft.IconButton(
                                        icon=ft.Icons.DELETE_OUTLINE_ROUNDED,
                                        icon_size=18,
                                        icon_color=ft.Colors.ERROR,
                                        tooltip="Удалить из списка",
                                        style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=8)),
                                        on_click=lambda e, i=idx: self.delete_link(i),
                                    ),
                                ],
                            ),
                        ],
                    ),
                )
            )


ADMIN_DENIED_AT_STARTUP = False


def main(page: ft.Page):
    icon_path = Path(__file__).parent / "assets" / "shield_icon.ico"
    if icon_path.exists():
        page.window.icon = str(icon_path.resolve())

    try:
        find_or_create_hosts()
    except Exception as err:
        logger.warning(f"Не удалось проверить или создать файл hosts без прав администратора: {err}")

    page.title = "Your Control"
    page.theme_mode = ft.ThemeMode.DARK
    page.theme = ft.Theme(
        color_scheme_seed=ft.Colors.INDIGO,
        use_material3=True,
    )
    page.window.width = 860
    page.window.height = 620
    page.window.min_width = 560
    page.window.min_height = 440
    page.padding = 24
    page.scroll = None

    app = ControlApp(page=page, admin_denied=ADMIN_DENIED_AT_STARTUP)
    page.add(app.root)
    app.check_admin_on_start()


if __name__ == "__main__":
    if not is_admin():
        if request_admin_elevation():
            sys.exit(0)
        else:
            ADMIN_DENIED_AT_STARTUP = True

    ft.run(main)
