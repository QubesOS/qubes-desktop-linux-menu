# -*- encoding: utf8 -*-
#
# The Qubes OS Project, http://www.qubes-os.org
#
# Copyright (C) 2023 Marta Marczykowska-Górecka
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
from ..appmenu import AppMenu
from qubesadmin.tests.mock_app import (
    MockQubesComplete,
    MockDispatcher,
    MockQube,
)


def test_app_menu_conffeatures():
    qapp = MockQubesComplete()

    qapp._qubes["test-vm2"] = MockQube(
        name="test-vm2", qapp=qapp, features={"menu-favorites": ""}
    )
    qapp._qubes["dom0"].features["menu-initial-page"] = "favorites_page"
    qapp._qubes["dom0"].features["menu-sort-running"] = "1"
    qapp._qubes["dom0"].features["menu-position"] = ""
    qapp._qubes["dom0"].features["menu-disable-recent"] = "1"
    qapp.update_vm_calls()

    dispatcher = MockDispatcher(qapp)
    app_menu = AppMenu(qapp, dispatcher)

    app_menu.perform_setup()

    # check that initial page is correct
    assert app_menu.initial_page == "favorites_page"
    assert app_menu.sort_running
    assert app_menu.appmenu_position == "mouse"
    assert app_menu.disable_recent == True


def test_app_menu_conffeatures_default():
    qapp = MockQubesComplete()

    # make sure the features exist, but should not be shown
    qapp._qubes["test-vm2"] = MockQube(
        name="test-vm2",
        qapp=qapp,
        features={
            "menu-favorites": "",
            "menu-initial-page": "fake",
            "menu-sort-running": "fake",
            "menu-position": "fake",
            "menu-disable-recent": "",
        },
    )
    qapp.update_vm_calls()

    dispatcher = MockDispatcher(qapp)
    app_menu = AppMenu(qapp, dispatcher)

    app_menu.perform_setup()

    # check that default configuration is correct
    assert app_menu.initial_page == "app_page"
    assert not app_menu.sort_running
    assert app_menu.appmenu_position == "mouse"
    assert not app_menu.disable_recent


def test_appmenu_options():
    qapp = MockQubesComplete()

    qapp._qubes["test-vm2"] = MockQube(
        name="test-vm2", qapp=qapp, features={"menu-favorites": ""}
    )
    qapp._qubes["dom0"].features["menu-initial-page"] = "app_page"
    qapp._qubes["dom0"].features["menu-sort-running"] = "1"
    qapp._qubes["dom0"].features["menu-position"] = "top-left"
    qapp._qubes["dom0"].features["menu-disable-recent"] = ""
    qapp.update_vm_calls()

    dispatcher = MockDispatcher(qapp)
    app_menu = AppMenu(qapp, dispatcher)

    app_menu.perform_setup()

    assert app_menu.initial_page == "app_page"
    assert not app_menu.keep_visible
    options = {"keep-visible": True, "page": "2"}

    app_menu.parse_options(options)

    assert app_menu.initial_page == "favorites_page"
    assert app_menu.keep_visible
    assert app_menu.appmenu_position == "top-left"


def test_appmenu_positioning():
    qapp = MockQubesComplete()

    qapp._qubes["test-vm2"] = MockQube(
        name="test-vm2", qapp=qapp, features={"menu-favorites": ""}
    )
    qapp._qubes["dom0"].features["menu-initial-page"] = "app_page"
    qapp._qubes["dom0"].features["menu-sort-running"] = "1"
    qapp._qubes["dom0"].features["menu-position"] = ""
    qapp._qubes["dom0"].features["menu-disable-recent"] = ""
    qapp.update_vm_calls()

    dispatcher = MockDispatcher(qapp)
    app_menu = AppMenu(qapp, dispatcher)

    app_menu.perform_setup()

    # Note: Relying on gravity is to assert changes is useless here.
    assert app_menu.main_window
    app_menu.appmenu_position = "mouse"
    app_menu.reposition()
    app_menu.appmenu_position = "top-left"
    app_menu.reposition()
    assert app_menu.main_window.get_position() == (0, 0)
    app_menu.appmenu_position = "top-right"
    app_menu.reposition()
    assert app_menu.main_window.get_position() == (
        app_menu.main_window.get_screen().get_width()
        - app_menu.main_window.get_size().width,
        0,
    )
    app_menu.appmenu_position = "bottom-left"
    app_menu.reposition()
    assert app_menu.main_window.get_position() == (
        0,
        app_menu.main_window.get_screen().get_height()
        - app_menu.main_window.get_size().height,
    )
    app_menu.appmenu_position = "bottom-right"
    app_menu.reposition()
    assert app_menu.main_window.get_position() == (
        app_menu.main_window.get_screen().get_width()
        - app_menu.main_window.get_size().width,
        app_menu.main_window.get_screen().get_height()
        - app_menu.main_window.get_size().height,
    )


def test_appmenu_positioning_layer_shell():
    """Changing the position under Wayland must not leave stale anchors."""
    # pylint: disable=import-outside-toplevel
    from unittest import mock
    from gi.repository import GtkLayerShell

    qapp = MockQubesComplete()
    qapp._qubes["dom0"].features["menu-initial-page"] = "app_page"
    qapp._qubes["dom0"].features["menu-sort-running"] = ""
    qapp._qubes["dom0"].features["menu-position"] = "bottom-left"
    qapp._qubes["dom0"].features["menu-disable-recent"] = ""
    qapp.update_vm_calls()

    dispatcher = MockDispatcher(qapp)
    app_menu = AppMenu(qapp, dispatcher)
    app_menu.perform_setup()
    assert app_menu.main_window

    edge = GtkLayerShell.Edge
    anchors = {e: False for e in (edge.TOP, edge.BOTTOM, edge.LEFT, edge.RIGHT)}

    def set_anchor(window, which, anchored):
        assert window is app_menu.main_window
        anchors[which] = anchored

    expected = {
        "top-left": {edge.TOP, edge.LEFT},
        "top-right": {edge.TOP, edge.RIGHT},
        "bottom-left": {edge.BOTTOM, edge.LEFT},
        "bottom-right": {edge.BOTTOM, edge.RIGHT},
    }

    app_menu.layer_shell = True
    with mock.patch.object(GtkLayerShell, "set_anchor", side_effect=set_anchor):
        # Walk every transition between corners, starting from the
        # configured bottom-left.
        for position in [
            "bottom-left",
            "top-left",
            "top-right",
            "bottom-right",
            "bottom-left",
            "top-right",
            "top-left",
            "bottom-right",
        ]:
            app_menu.appmenu_position = position
            app_menu.reposition()
            assert {e for e, a in anchors.items() if a} == expected[position]

        # "mouse" is not supported under Wayland and leaves anchors alone.
        app_menu.appmenu_position = "mouse"
        app_menu.reposition()
        assert {e for e, a in anchors.items() if a} == expected["bottom-right"]
