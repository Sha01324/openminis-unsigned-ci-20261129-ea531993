"""Apply the self-sign storage fix to a disposable, pinned upstream checkout."""
import argparse
from pathlib import Path

ROOT_PROPERTY = '''    /// Real App Group when entitled; otherwise private storage for this app only.
    /// Extension sharing still requires a provisioned App Group; this is not one.
    nonisolated static var minisStorageContainerRoot: URL {
        FileManager.default.containerURL(
            forSecurityApplicationGroupIdentifier: SharedContainerStore.appGroupID
        ) ?? URL(fileURLWithPath: NSHomeDirectory(), isDirectory: true)
            .appendingPathComponent("Library/Application Support/MinisStandaloneGroup", isDirectory: true)
    }

'''

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Pinned source drift: expected one match for " + old[:100])
    return text.replace(old, new, 1)


def apply(root):
    root = Path(root)
    chat = root / 'src/ios/Agent/Chat/AIChatViewModel+RequestBudget.swift'
    app = root / 'src/ios/MinisApp.swift'
    project = root / 'src/ios/Minis.xcodeproj/project.pbxproj'
    original = {p: p.read_text() for p in (chat, app, project)}
    updates = {}
    text = original[chat]
    text = replace_once(text, '    /// App Group container root for FileProvider-visible directories.\n',
                        ROOT_PROPERTY + '    /// App Group container root for FileProvider-visible directories.\n')
    text = replace_once(text, '''        FileManager.default.containerURL(
            forSecurityApplicationGroupIdentifier: SharedContainerStore.appGroupID
        )!.appendingPathComponent("MinisFileProvider", isDirectory: true)''',
                        '''        minisStorageContainerRoot.appendingPathComponent("MinisFileProvider", isDirectory: true)''')
    text = replace_once(text, '''        let url = FileManager.default.containerURL(
            forSecurityApplicationGroupIdentifier: SharedContainerStore.appGroupID
        )!.appendingPathComponent("MinisConfig", isDirectory: true)''',
                        '''        let url = minisStorageContainerRoot.appendingPathComponent("MinisConfig", isDirectory: true)''')
    updates[chat] = text
    updates[app] = replace_once(original[app],
        '        let container = fm.containerURL(forSecurityApplicationGroupIdentifier: "group.com.openminis.app")!',
        '        let container = AIChatViewModel.minisStorageContainerRoot')
    text = original[project]
    # Keep all shipped extensions under the new main bundle ID. Test targets are unchanged.
    for suffix in ('', '.ShareExtension', '.FileProvider', '.AgentWidget'):
        old = 'PRODUCT_BUNDLE_IDENTIFIER = com.openminis.app' + suffix + ';'
        new = 'PRODUCT_BUNDLE_IDENTIFIER = com.openminis.app.standalone' + suffix + ';'
        if text.count(old) != 2:
            raise ValueError('Unexpected target count: ' + old)
        text = text.replace(old, new)
    # Archive overrides the build number for every shipped target; do not mask source version.
    updates[project] = text
    # Validate every edit before the first write. Original backups are never passed here.
    for path, text in updates.items():
        if text == original[path]:
            raise ValueError('No change: ' + str(path))
    for path, text in updates.items():
        path.write_text(text)
    return [str(p.relative_to(root)) for p in updates]


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('source')
    a = p.parse_args()
    for name in apply(a.source):
        print('patched=' + name)
