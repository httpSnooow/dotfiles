// Curated workflow actions for the Windows 11 Hyprland-style setup
// Managed by chezmoi (extras/nilesoft-shell/imports/hyprland-actions.nss)

$has_admin = key.shift()
$tip_admin = ["Hold SHIFT to run as Administrator", tip.warning, 1.0]
$agy_exe = '@user.localappdata\Programs\Antigravity IDE\Antigravity IDE.exe'
$vscode_exe = '@sys.prog\Microsoft VS Code\Code.exe'

// 1-click Terminal & File Manager actions (dirs, drives, background, or parent dir of selected file)
item(
	type='file|dir|drive|back.dir|back.drive|desktop'
	mode='single'
	pos=1
	sep='top'
	title='Open in WezTerm'
	tip=tip_admin
	admin=has_admin
	image=\uE14D
	cmd='wezterm-gui.exe'
	args='start --always-new-process --cwd "@sel.dir"'
)

item(
	type='dir|drive|back.dir|back.drive'
	mode='single'
	pos=2
	title='Open in Yazi'
	image=\uE253
	cmd='wezterm-gui.exe'
	args='start --always-new-process --cwd "@sel.path" -- yazi "@sel.path"'
)

// 1-click Editor actions
item(
	type='file'
	mode='single'
	pos=2
	title='Edit in Neovim'
	image=\uE17A
	cmd='wezterm-gui.exe'
	args='start --always-new-process --cwd "@sel.dir" -- nvim "@sel.path"'
)

item(
	where=path.exists(agy_exe)
	type='file|dir|back.dir'
	mode='single'
	pos=3
	title='Open in Antigravity IDE'
	image=\uE26E
	cmd=agy_exe
	args='"@sel.path"'
)

item(
	where=path.exists(vscode_exe)
	type='file|dir|back.dir'
	mode='single'
	pos=4
	sep='bottom'
	title='Open in VS Code'
	image=\uE272
	cmd=vscode_exe
	args='"@sel.path"'
)

// 1-click Copy Path (hold Shift for extra path variants)
item(
	where=sel.count > 0
	type='file|dir|drive|back.dir|back.drive'
	mode='multiple'
	vis=!key.shift()
	title='Copy Path'
	tip=sel.path
	image=icon.copy_path
	cmd=command.copy(sel(false, "\n"))
)

menu(
	where=sel.count > 0
	type='file|dir|drive|back.dir|back.drive'
	mode='multiple'
	vis=key.shift()
	title='Copy Path...'
	image=icon.copy_path
)
{
	item(title='Full path' tip=sel.path cmd=command.copy(sel(false, "\n")))
	item(mode='single' where=sel.file.name.len > 0 title='Name (@sel.file.name)' cmd=command.copy(sel.file.name))
	item(mode='single' where=sel.parent.len > 3 title='Parent folder' cmd=command.copy(sel.parent))
}

// Power-user tools — visible only when holding SHIFT so normal right-click stays minimal
menu(
	type='file|dir|drive|back.dir|back.drive|desktop'
	mode='multiple'
	vis=key.shift()
	sep='both'
	title='System'
	image=\uE0F3
)
{
	item(title='Toggle hidden files' image=icon.show_hidden_files cmd=command.togglehidden)
	item(title='Toggle file extensions' image=icon.show_file_extensions cmd=command.toggleext)
	separator
	item(
		type='file|dir|back.dir|drive'
		title='Take ownership'
		image=[\uE194, #fb4934]
		admin
		cmd='cmd.exe'
		args='/K takeown /f "@sel.path" @if(sel.type==1,null,"/r /d y") && icacls "@sel.path" /grant *S-1-5-32-544:F @if(sel.type==1,"/c /l","/t /c /l /q")'
	)
	separator
	item(title='Reload Nilesoft Shell' image=\uE249 cmd='"@app.exe"' args='-r')
	item(title='Restart Explorer' image=\uE0CE cmd=command.restart_explorer)
}
