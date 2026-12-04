# -*- encoding: utf8 -*-
#
# The Qubes OS Project, http://www.qubes-os.org
#
# Copyright (C) 2020 Marta Marczykowska-Górecka
#                               <marmarta@invisiblethingslab.com>
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU Lesser General Public License as published by
# the Free Software Foundation; either version 2.1 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License along
# with this program; if not, see <http://www.gnu.org/licenses/>.

from types import SimpleNamespace
from unittest.mock import Mock, patch

from qubesadmin.tests.mock_app import MockDispatcher

from ..app_widgets import BaseAppEntry, FavoritesAppEntry
from ..custom_widgets import StartControlItem
from ..desktop_file_manager import ApplicationInfo, DesktopFileManager
from ..favorites_page import FavoritesPage
from ..vm_manager import VMManager


def test_add_to_favorites(tmp_path, test_qapp):
    app_info = ApplicationInfo(test_qapp, tmp_path)
    vm = test_qapp.domains["test-vm"]
    app_info.vm = vm
    app_info.app_name = "Test App"
    app_info.entry_name = "org.test.app"
    app_info.app_icon = None
    app_info.vm_icon = None
    vm.features = {}  # overwrite smart features object with a dumb dict

    base_entry = BaseAppEntry(app_info)
    base_entry.menu._add_to_favorites()

    assert vm.features.get("menu-favorites") == "org.test.app"

    base_entry.menu._add_to_favorites()
    base_entry.menu._add_to_favorites()

    assert vm.features.get("menu-favorites") == "org.test.app"

    mock_manager = Mock()

    fav_entry = FavoritesAppEntry(app_info, mock_manager)
    fav_entry._remove_from_favorites()
    assert vm.features.get("menu-favorites") == ""
    base_entry.menu._add_to_favorites()
    assert vm.features.get("menu-favorites") == "org.test.app"

    second_app_info = ApplicationInfo(test_qapp, tmp_path)
    second_app_info.vm = vm
    second_app_info.app_name = "Second App"
    second_app_info.entry_name = "org.second.app"
    second_app_info.app_icon = None
    second_app_info.vm_icon = None

    second_base_entry = BaseAppEntry(second_app_info)
    second_fav_entry = FavoritesAppEntry(second_app_info, mock_manager)

    assert vm.features.get("menu-favorites") == "org.test.app"
    second_base_entry.menu._add_to_favorites()
    assert vm.features.get("menu-favorites") == "org.test.app org.second.app"
    second_fav_entry._remove_from_favorites()
    assert vm.features.get("menu-favorites") == "org.test.app"
    second_base_entry.menu._add_to_favorites()
    fav_entry._remove_from_favorites()
    assert vm.features.get("menu-favorites") == "org.second.app"


def test_pin_start_without_desktop_file(tmp_path, test_qapp, test_builder):
    dispatcher = MockDispatcher(test_qapp)
    vm_manager = VMManager(test_qapp, dispatcher)
    dom0 = test_qapp.domains["dom0"]
    dom0.features = {}
    with patch.object(DesktopFileManager, "desktop_dirs", [tmp_path]):
        desktop_file_manager = DesktopFileManager(test_qapp)
    favorites = FavoritesPage(
        test_qapp, test_builder, desktop_file_manager, dispatcher, vm_manager
    )
    vm_entry = vm_manager.vms["test-red"]
    start = StartControlItem()
    app = Mock()
    app.get_currently_selected_vm.return_value = vm_entry
    toplevel = Mock()
    toplevel.get_application.return_value = app

    start.update_state(vm_entry)
    right_click = SimpleNamespace(button=3)
    feature = "menu-favorites"
    feature_event = f"domain-feature-set:{feature}"
    with (
        patch.object(start, "get_toplevel", return_value=toplevel),
        patch.object(start.menu, "popup_at_pointer") as popup,
    ):
        start.show_menu(None, right_click)
        popup.assert_called_once()
        start.menu.add_menu_item.activate()
        assert dom0.features[feature] == vm_entry.start_vm_desktop_file_name
        favorites._feature_set(dom0, feature_event, feature)
        (favorite,) = favorites.app_list.get_children()
        assert favorite.vm_label.get_text() == "test-red"

        with (
            patch.object(favorite, "get_toplevel", return_value=toplevel),
            patch("qubes_menu.app_widgets.run_detached") as run,
        ):
            favorites._app_clicked(None, favorite)
            run.assert_called_once_with(
                ["qvm-start", "--quiet", "--", "test-red"]
            )
        app.hide_menu.assert_called_once()

        start.show_menu(None, right_click)
        assert start.menu.add_menu_item.get_active()
        assert not start.menu.add_menu_item.get_sensitive()
        favorite.remove_item.activate()
        favorites._feature_set(dom0, feature_event, feature)
        start.show_menu(None, right_click)
        assert dom0.features[feature] == ""
        assert not favorites.app_list.get_children()
        assert not vm_entry.entries
        assert start.menu.add_menu_item.get_sensitive()
        assert not start.menu.add_menu_item.get_active()

        vm_entry.power_state = "Running"
        start.update_state(vm_entry)
        popup.reset_mock()
        start.show_menu(None, right_click)
        popup.assert_not_called()


def test_saved_start_favorite_survives_launcher_removal(
    tmp_path, test_qapp, test_builder
):
    dispatcher = MockDispatcher(test_qapp)
    vm_manager = VMManager(test_qapp, dispatcher)
    vm_entry = vm_manager.vms["test-red"]
    launcher = tmp_path / vm_entry.start_vm_desktop_file_name
    launcher.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=test-red: Start qube\n"
        "Exec=qvm-start --quiet test-red\n"
        "Categories=System;X-Qubes-VM;\n"
    )
    dom0 = test_qapp.domains["dom0"]
    dom0.features = {"menu-favorites": launcher.name}
    with patch.object(DesktopFileManager, "desktop_dirs", [tmp_path]):
        desktop_file_manager = DesktopFileManager(test_qapp)
    favorites = FavoritesPage(
        test_qapp, test_builder, desktop_file_manager, dispatcher, vm_manager
    )

    (favorite,) = favorites.app_list.get_children()
    assert favorite.app_info.vm == vm_entry.vm

    launcher.unlink()
    desktop_file_manager.remove_file(launcher)
    assert favorites.app_list.get_children() == [favorite]

    favorites._domain_deleted(None, "domain-delete", vm_entry.vm_name)
    assert not favorites.app_list.get_children()


def test_correct_menu_states(tmp_path, test_qapp):

    app_info = ApplicationInfo(test_qapp, tmp_path)
    vm = test_qapp.domains["test-vm"]
    app_info.vm = vm
    app_info.app_name = "Test App"
    app_info.entry_name = "org.test.app"
    app_info.app_icon = None
    app_info.vm_icon = None
    vm.features = {}  # overwrite smart features object with a dumb dict

    base_entry = BaseAppEntry(app_info)

    # initially, menu should have unselected add to favorites
    base_entry.menu.set_menu_state()
    assert not base_entry.menu.add_menu_item.get_active()
    assert base_entry.menu.add_menu_item.get_sensitive()

    # add to favorites
    base_entry.menu.add_menu_item.activate()

    # simulate creating a favorites entry
    mock_manager = Mock()
    fav_entry = FavoritesAppEntry(app_info, mock_manager)

    # menu should have selected add to favorites
    base_entry.menu.set_menu_state()
    assert base_entry.menu.add_menu_item.get_active()
    assert not base_entry.menu.add_menu_item.get_sensitive()

    # now remove from favorites
    fav_entry._remove_from_favorites()
    app_info.entries.remove(fav_entry)

    base_entry.menu.set_menu_state()
    assert not base_entry.menu.add_menu_item.get_active()
    assert base_entry.menu.add_menu_item.get_sensitive()


def test_add_to_favorites_dom0(tmp_path, test_qapp):
    app_info = ApplicationInfo(test_qapp, tmp_path)
    app_info.app_name = "Test App"
    app_info.entry_name = "org.test.app"
    app_info.app_icon = None
    app_info.vm_icon = None

    vm = test_qapp.domains["dom0"]
    vm.features = {}  # overwrite smart features object with a dumb dict

    base_entry = BaseAppEntry(app_info)
    base_entry.menu._add_to_favorites()

    assert vm.features.get("menu-favorites") == "org.test.app"

    base_entry.menu._add_to_favorites()
    base_entry.menu._add_to_favorites()

    assert vm.features.get("menu-favorites") == "org.test.app"

    mock_manager = Mock()

    fav_entry = FavoritesAppEntry(app_info, mock_manager)
    fav_entry._remove_from_favorites()
    assert vm.features.get("menu-favorites") == ""
    base_entry.menu._add_to_favorites()
    assert vm.features.get("menu-favorites") == "org.test.app"

    second_app_info = ApplicationInfo(test_qapp, tmp_path)
    second_app_info.vm = vm
    second_app_info.app_name = "Second App"
    second_app_info.entry_name = "org.second.app"
    second_app_info.app_icon = None
    second_app_info.vm_icon = None

    second_base_entry = BaseAppEntry(second_app_info)
    second_fav_entry = FavoritesAppEntry(second_app_info, mock_manager)

    assert vm.features.get("menu-favorites") == "org.test.app"
    second_base_entry.menu._add_to_favorites()
    assert vm.features.get("menu-favorites") == "org.test.app org.second.app"
    second_fav_entry._remove_from_favorites()
    assert vm.features.get("menu-favorites") == "org.test.app"
    second_base_entry.menu._add_to_favorites()
    fav_entry._remove_from_favorites()
    assert vm.features.get("menu-favorites") == "org.second.app"
