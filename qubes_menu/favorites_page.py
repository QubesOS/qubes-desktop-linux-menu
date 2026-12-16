# -*- encoding: utf8 -*-
#
# The Qubes OS Project, http://www.qubes-os.org
#
# Copyright (C) 2021 Marta Marczykowska-Górecka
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
"""
Qubes App Menu favorites page and related widgets.
"""

import logging
from functools import partial

import qubesadmin.events
from .desktop_file_manager import DesktopFileManager
from .app_widgets import AppEntry, FavoritesAppEntry
from .vm_manager import VMManager
from .page_handler import MenuPage
from . import constants

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

logger = logging.getLogger("qubes-appmenu")


class FavoritesPage(MenuPage):
    """
    Helper class for managing the entirety of Favorites menu page.
    """

    def __init__(
        self,
        qapp: qubesadmin.Qubes,
        builder: Gtk.Builder,
        desktop_file_manager: DesktopFileManager,
        dispatcher: qubesadmin.events.EventsDispatcher,
        vm_manager: VMManager,
    ):
        self.qapp = qapp
        self.desktop_file_manager = desktop_file_manager
        self.dispatcher = dispatcher
        self.vm_manager = vm_manager

        self.sort_names: bool | None = (
            None  # sort by app name, AZ (True) or ZA (False)
        )
        self.sort_qubes: bool | None = (
            None  # sort by qube name, AZ (True) or ZA (False)
        )

        self.page_widget: Gtk.Box = builder.get_object("favorites_page")

        self.sort_qube_az_button: Gtk.ToggleButton = builder.get_object(
            "favorites_qube_az_toggle"
        )
        self.sort_qube_za_button: Gtk.ToggleButton = builder.get_object(
            "favorites_qube_za_toggle"
        )
        self.sort_appname_az_button: Gtk.ToggleButton = builder.get_object(
            "favorites_appname_az_toggle"
        )
        self.sort_appname_za_button: Gtk.ToggleButton = builder.get_object(
            "favorites_appname_za_toggle"
        )
        self.sort_buttons = [
            self.sort_appname_za_button,
            self.sort_appname_az_button,
            self.sort_qube_az_button,
            self.sort_qube_za_button,
        ]
        self.sort_qube_az_button.connect(
            "toggled", partial(self._button_toggled, "sort_qubes", True)
        )
        self.sort_qube_za_button.connect(
            "toggled", partial(self._button_toggled, "sort_qubes", False)
        )
        self.sort_appname_az_button.connect(
            "toggled", partial(self._button_toggled, "sort_names", True)
        )
        self.sort_appname_za_button.connect(
            "toggled", partial(self._button_toggled, "sort_names", False)
        )

        self.app_list: Gtk.ListBox = builder.get_object("fav_app_list")
        self.app_list.connect("row-activated", self._app_clicked)

        self.app_list.set_sort_func(self._favorites_sort)
        self.desktop_file_manager.register_callback(self._app_info_callback)
        self._load_start_favorites(self._get_local_favorites())
        self.app_list.show_all()
        self.app_list.invalidate_sort()
        self.app_list.set_selection_mode(Gtk.SelectionMode.NONE)

        self.dispatcher.add_handler(
            f"domain-feature-delete:{constants.FAVORITES_FEATURE}",
            self._feature_deleted,
        )
        self.dispatcher.add_handler(
            f"domain-feature-set:{constants.FAVORITES_FEATURE}",
            self._feature_set,
        )
        self.dispatcher.add_handler("domain-add", self._domain_added)
        self.dispatcher.add_handler("domain-delete", self._domain_deleted)

        self.sort_appname_az_button.toggled()

    def _load_vms_favorites(self, vm):
        """
        Load favorites for all existing VMs, based on VM feature specified in
        constants.py file.
        """
        if isinstance(vm, str):
            try:
                vm = self.qapp.domains[vm]
            except KeyError:
                return
        favorites = vm.features.get(constants.FAVORITES_FEATURE, "").split()

        for app_info in self.desktop_file_manager.get_app_infos():
            if app_info.entry_name in favorites and app_info.favorite_vm == vm:
                self._add_from_app_info(app_info)
        if vm.name == self.qapp.local_name:
            self._load_start_favorites(favorites)
        self.app_list.invalidate_sort()
        self.app_list.show_all()

    def _get_local_favorites(self):
        return (
            self.qapp.domains[self.qapp.local_name]
            .features.get(constants.FAVORITES_FEATURE, "")
            .split()
        )

    def _load_start_favorites(self, favorites):
        for vm_entry in self.vm_manager.vms.values():
            self._load_start_favorite(vm_entry, favorites)

    def _load_start_favorite(self, vm_entry, favorites):
        if (
            vm_entry
            and not vm_entry.internal
            and vm_entry.start_vm_desktop_file_name in favorites
            and vm_entry.start_app_info
        ):
            self._add_from_app_info(vm_entry.start_app_info)

    def _app_info_callback(self, app_info):
        """Callback to be executed on every newly loaded ApplicationInfo."""
        feature = app_info.favorite_vm.features.get(
            constants.FAVORITES_FEATURE, ""
        ).split()
        if app_info.entry_name in feature:
            self._add_from_app_info(app_info)

    def _add_from_app_info(self, app_info):
        entry_name = app_info.entry_name
        if (
            not app_info.vm
            and entry_name
            and entry_name.startswith(constants.START_DESKTOP_PREFIX)
            and entry_name.endswith(constants.START_DESKTOP_SUFFIX)
        ):
            # The built-in action handles this ID even if the file disappears.
            return
        if any(isinstance(row, FavoritesAppEntry) for row in app_info.entries):
            return
        entry = FavoritesAppEntry(app_info, self.vm_manager)
        self.app_list.add(entry)

    @staticmethod
    def _app_clicked(_widget, row: AppEntry):
        row.run_app(row.app_info.vm)

    def _feature_deleted(self, vm, event, _feature, *_args, **_kwargs):
        """Callback to be executed when a VM feature is deleted, and also
        used for loading favorites when VM feature is changed."""
        try:
            for child in self.app_list.get_children():
                app_info = child.app_info
                if str(app_info.favorite_vm) == str(vm) or (
                    event == "domain-delete" and str(app_info.vm) == str(vm)
                ):
                    app_info.entries.remove(child)
                    child.destroy()
            self.app_list.invalidate_sort()
        except Exception as ex:  # pylint: disable=broad-except
            logger.warning(
                "Encountered problem removing favorite entry: %s", repr(ex)
            )

    def _feature_set(self, vm, event, feature, *_args, **_kwargs):
        """When VM feature specified in constants.py is changed, all existing
        favorites menu entries for this VM will be removed and then loaded
        afresh from the feature."""
        try:
            self._feature_deleted(vm, event, feature)
            self._load_vms_favorites(vm)
        except Exception as ex:  # pylint: disable=broad-except
            logger.warning(
                "Encountered problem adding favorite entry: %s", repr(ex)
            )

    def _domain_added(self, _submitter, _event, vm, **_kwargs):
        """On a newly created domain, load all favorites from features
        (the VM might have been restored from backup with features already
        there)"""
        self._load_vms_favorites(vm)
        self._load_start_favorite(
            self.vm_manager.load_vm_from_name(str(vm)),
            self._get_local_favorites(),
        )

    def _domain_deleted(self, _submitter, event, vm, **_kwargs):
        """On domain delete, all related features should be removed."""
        self._feature_deleted(vm, event, None)

    def initialize_page(self):
        """Favorites page does not require additional post-init setup"""

    def _button_toggled(self, var_name, state, widget, *_args):
        if not widget.get_active():
            return
        self.sort_names = None
        self.sort_qubes = None
        setattr(self, var_name, state)
        for button in self.sort_buttons:
            if button == widget:
                continue
            button.set_active(False)
        self.app_list.invalidate_sort()

    def _favorites_sort(self, x: FavoritesAppEntry, y: FavoritesAppEntry):
        sort_name_x = x.app_info.app_name or ""
        sort_name_y = y.app_info.app_name or ""

        if self.sort_qubes is not None:
            sort_name_x = (
                (x.app_info.vm.name if x.app_info.vm else "")
                + " | "
                + sort_name_x
            )
            sort_name_y = (
                (y.app_info.vm.name if y.app_info.vm else "")
                + " | "
                + sort_name_y
            )
            if self.sort_qubes:
                return sort_name_x > sort_name_y
            return sort_name_x < sort_name_y

        if self.sort_names:
            return sort_name_x > sort_name_y
        return sort_name_x < sort_name_y
