"""Run the actual path getters with an injected FileManager on Linux/macOS.
This tests path selection, not iOS entitlements or on-device app startup.
"""
import argparse
import os
from pathlib import Path
import resource
import shutil
import subprocess
import tempfile
from apply_selfsign_patch import apply

SWIFT_SHIM = '''import Foundation
private var groupURL: URL? = nil
private var sandbox = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
private func NSHomeDirectory() -> String { sandbox.path }
private struct FileManager {
    static let `default` = FileManager()
    func containerURL(forSecurityApplicationGroupIdentifier id: String) -> URL? {
        precondition(id == "group.com.openminis.app")
        return groupURL
    }
    func createDirectory(at url: URL, withIntermediateDirectories flag: Bool) throws {
        try Foundation.FileManager.default.createDirectory(at: url, withIntermediateDirectories: flag)
    }
}
private enum SharedContainerStore { static let appGroupID = "group.com.openminis.app" }
private enum AIChatViewModel {
'''
SWIFT_TEST = '''
}
let fm = Foundation.FileManager.default
let firstRoot = AIChatViewModel.minisAppGroupRoot
let expected = sandbox.appendingPathComponent("Library/Application Support/MinisStandaloneGroup", isDirectory: true)
precondition(firstRoot == expected.appendingPathComponent("MinisFileProvider", isDirectory: true))
let config = AIChatViewModel.minisConfigRoot
precondition(config == expected.appendingPathComponent("MinisConfig", isDirectory: true))
precondition(!config.path.hasPrefix(firstRoot.path + "/"))
precondition(!config.path.hasPrefix(sandbox.appendingPathComponent("Documents").path + "/"))
try fm.createDirectory(at: AIChatViewModel.minisMemoryPersistentDir, withIntermediateDirectories: true)
let marker = AIChatViewModel.minisMemoryPersistentDir.appendingPathComponent("probe.txt")
try Data("retained".utf8).write(to: marker)
precondition((try? String(contentsOf: marker, encoding: .utf8)) == "retained")
precondition(AIChatViewModel.minisAppGroupRoot == firstRoot)
precondition(AIChatViewModel.minisSkillsPersistentDir.deletingLastPathComponent() == firstRoot)
precondition(AIChatViewModel.minisSharedPersistentDir.deletingLastPathComponent() == firstRoot)
print("PASS nil_group_private_persistent_storage")
print("PASS private_config_not_inside_fileprovider_or_documents")
let entitled = sandbox.appendingPathComponent("real-group", isDirectory: true)
groupURL = entitled
precondition(AIChatViewModel.minisAppGroupRoot == entitled.appendingPathComponent("MinisFileProvider", isDirectory: true))
precondition(AIChatViewModel.minisConfigRoot == entitled.appendingPathComponent("MinisConfig", isDirectory: true))
precondition((try? String(contentsOf: marker, encoding: .utf8)) == "retained")
print("PASS entitled_group_unchanged_no_data_moved")
groupURL = nil
let previousRoot = AIChatViewModel.minisAppGroupRoot
sandbox = sandbox.appendingPathComponent("other-app-sandbox", isDirectory: true)
precondition(AIChatViewModel.minisAppGroupRoot != previousRoot)
print("PASS_separate_app_sandboxes_do_not_share")
'''


def getters(root):
    text = (root/'src/ios/Agent/Chat/AIChatViewModel+RequestBudget.swift').read_text()
    start = text.find('    /// Real App Group when entitled;')
    if start < 0:
        start = text.index('    /// App Group container root for FileProvider-visible directories.')
    end = text.index('    /// Persistent storage directory for MCP server configs', start)
    return text[start:end]


def compile_run(code, folder):
    path = folder/'Paths.swift'
    path.write_text(SWIFT_SHIM + code + SWIFT_TEST)
    compiler = os.environ.get('SWIFTC', 'swiftc')
    subprocess.run([compiler, '-swift-version', '5', str(path), '-o', str(folder/'Paths')], check=True)
    return subprocess.run([str(folder/'Paths'), str(folder/'sandbox')], capture_output=True, text=True)


def main(source):
    # Avoid core dumps when deliberately reproducing the old nil unwrap.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    files = ('src/ios/Agent/Chat/AIChatViewModel+RequestBudget.swift', 'src/ios/MinisApp.swift',
             'src/ios/Minis.xcodeproj/project.pbxproj')
    with tempfile.TemporaryDirectory(prefix='minis-selfsign-test-') as tmp:
        root = Path(tmp)/'source'
        for name in files:
            dest = root/name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source/name, dest)
        old = getters(root)
        changes = apply(root)
        assert len(changes) == 3
        before = Path(tmp)/'before'; before.mkdir()
        result = compile_run(old, before)
        assert result.returncode != 0, 'Expected original source to fail with nil group'
        assert 'Unexpectedly found nil' in result.stderr, result.stderr[:2000]
        print('PASS original_nil_unwrap_reproduced', flush=True)
        after = Path(tmp)/'after'; after.mkdir()
        result = compile_run(getters(root), after)
        assert result.returncode == 0, result.stderr[:2000]
        print(result.stdout, end='')
        app = (root/'src/ios/MinisApp.swift').read_text()
        assert 'let container = AIChatViewModel.minisStorageContainerRoot' in app
        assert '"group.com.openminis.app")!' not in app
        project = (root/'src/ios/Minis.xcodeproj/project.pbxproj').read_text()
        assert 'PRODUCT_BUNDLE_IDENTIFIER = com.openminis.app;' not in project
        assert project.count('PRODUCT_BUNDLE_IDENTIFIER = com.openminis.app.standalone') == 8
        print('PASS migration_uses_same_resolved_root')
        print('PASS main_and_extensions_use_distinct_ascii_bundle_ids')
        try:
            apply(root)
            raise AssertionError('Double patch should fail closed')
        except ValueError:
            pass
        print('PASS source_drift_or_double_patch_rejected')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('source', type=Path)
    main(p.parse_args().source)
