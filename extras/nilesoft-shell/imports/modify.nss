// Declutter default Windows Explorer context menu entries (Hyprland minimal profile)
// Managed by chezmoi (extras/nilesoft-shell/imports/modify.nss)

// Remove noisy / unused legacy Windows actions completely
modify(mode=mode.multiple
	where=this.id(
		id.restore_previous_versions,
		id.cast_to_device,
		id.give_access_to,
		id.include_in_library,
		id.print,
		id.rotate_left,
		id.rotate_right,
		id.open_powershell_window_here
	)
	vis=vis.remove)

// Remove redundant stock terminal entries (replaced by WezTerm in hyprland-actions.nss)
modify(type='*' find="open in terminal|open linux shell here|abrir no terminal" vis=vis.remove)

// Remove noisy third-party shell extensions (Git GUI/Bash, TreeSize, AMD Adrenalin, stock VS Code entry)
modify(type='*' find="open git*|*treesize*|*amd software*|abrir com code|open with code" vis=vis.remove)

// Keep Recycle Bin empty action prominent on desktop
modify(type="recyclebin" where=wnd.is_desktop and this.id==id.empty_recycle_bin pos=1 sep)

// Group Pin/Unpin items cleanly
modify(find="unpin*" pos="bottom" menu="Pin/Unpin")
modify(find="pin*" pos="top" menu="Pin/Unpin")

// Tuck secondary / rarely used actions under More Options
modify(mode=mode.multiple
	where=this.id(
		id.send_to,
		id.share,
		id.create_shortcut,
		id.set_as_desktop_background,
		id.map_network_drive,
		id.disconnect_network_drive,
		id.format,
		id.eject,
		id.customize_this_folder
	)
	pos=1 menu=title.more_options)
