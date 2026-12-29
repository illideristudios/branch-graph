"""The Swift language module: a file belongs to its target, and `import` lines name targets."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))

from branch_graph import languages  # noqa: E402
from branch_graph.languages.swift import MODULE as swift  # noqa: E402
from branch_graph.use_case import build_graph  # noqa: E402

KNOWN = {("App",), ("Core",), ("Net",), ("CoreTests",)}
PACKAGES = {
    "ios/Package.swift": 'let package = Package(name: "Phone")\n',
    "mac/Package.swift": 'let package = Package(name: "Desktop")\n',
}


class ModuleOfTest(unittest.TestCase):
    def test_swiftpm_target_is_the_directory_under_sources_or_tests(self):
        self.assertEqual(swift.module_of("Sources/Core/Models/User.swift", "."), ("Core",))
        self.assertEqual(swift.module_of("Tests/CoreTests/UserTests.swift", "."), ("CoreTests",))
        self.assertEqual(swift.module_of("Packages/Kit/Sources/Net/Client.swift", "."), ("Net",))

    def test_otherwise_the_first_directory_under_the_root(self):
        self.assertEqual(swift.module_of("ios/App/Views/Home.swift", "ios"), ("App",))
        self.assertEqual(swift.module_of("main.swift", "."), ("main",))

    def test_the_manifest_is_not_a_module(self):
        self.assertIsNone(swift.module_of("Package.swift", "."))
        self.assertIsNone(swift.module_of("Package@swift-5.9.swift", "."))

    def test_claims(self):
        self.assertTrue(swift.claims("a.swift"))
        self.assertFalse(swift.claims("a.swiftinterface"))

    def test_one_package_keeps_the_target_name(self):
        named = swift.configured({"Package.swift": 'let package = Package(name: "Notebook")\n'})
        self.assertEqual(named.module_of("Sources/App/App.swift", "."), ("App",))
        self.assertEqual(named.module_of("Packages/Kit/Sources/Net/Client.swift", "."), ("Net",))

    def test_several_packages_name_the_module_by_package_and_target(self):
        named = swift.configured(PACKAGES)
        self.assertEqual(named.module_of("ios/Sources/App/App.swift", "."), ("Phone", "App"))
        self.assertEqual(named.module_of("mac/Sources/App/App.swift", "."), ("Desktop", "App"))
        self.assertEqual(named.module_of("ios/Tests/AppTests/AppTests.swift", "."), ("Phone", "AppTests"))
        self.assertIsNone(named.module_of("ios/Package.swift", "."))

    def test_a_nested_package_owns_its_files(self):
        named = swift.configured({
            "Package.swift": 'let package = Package(name: "Root")\n',
            "Packages/Kit/Package.swift": 'let package = Package(name: "Kit")\n',
        })
        self.assertEqual(named.module_of("Sources/App/App.swift", "."), ("Root", "App"))
        self.assertEqual(named.module_of("Packages/Kit/Sources/Net/Client.swift", "."), ("Kit", "Net"))

    def test_a_repeated_package_name_keeps_the_path(self):
        named = swift.configured({
            "apps/ios/Package.swift": 'let package = Package(name: "App")\n',
            "apps/mac/Package.swift": 'let package = Package(name: "App")\n',
        })
        self.assertEqual(named.module_of("apps/ios/Sources/Core/Core.swift", "."), ("apps.ios", "Core"))
        self.assertEqual(named.module_of("apps/mac/Sources/Core/Core.swift", "."), ("apps.mac", "Core"))


class ImportsTest(unittest.TestCase):
    def imports(self, source, module=("App",)):
        return list(swift.imports("Sources/App/x.swift", module, source, KNOWN))

    def test_plain_import_with_its_line_and_system_modules_dropped(self):
        self.assertEqual(self.imports("import Foundation\nimport SwiftUI\n\nimport Core\n"), [(("Core",), 4)])

    def test_attributes_access_levels_and_kinds(self):
        src = "@testable import Core\npublic import Net\n@_exported import App\nimport struct Core.User\n@preconcurrency internal import Net.HTTP\n"
        self.assertEqual(self.imports(src, ("CoreTests",)), [(("Core",), 1), (("Net",), 2), (("App",), 3), (("Core",), 4), (("Net",), 5)])

    def test_not_an_import(self):
        self.assertEqual(self.imports("// import Core\nlet importance = 1\nimportCore()\n"), [])

    def test_an_import_prefers_the_same_package_then_a_unique_target(self):
        named = swift.configured(PACKAGES)
        known = {("Phone", "App"), ("Phone", "Core"), ("Desktop", "App"), ("Desktop", "Core"), ("Desktop", "Draw")}
        src = "import Core\nimport Draw\nimport Foundation\n"
        self.assertEqual(
            list(named.imports("ios/Sources/App/App.swift", ("Phone", "App"), src, known)),
            [(("Phone", "Core"), 1), (("Desktop", "Draw"), 2)],
        )
        self.assertEqual(
            list(named.imports("mac/Sources/App/App.swift", ("Desktop", "App"), src, known)),
            [(("Desktop", "Core"), 1), (("Desktop", "Draw"), 2)],
        )

    def test_an_ambiguous_target_is_left_unresolved(self):
        named = swift.configured(PACKAGES)
        known = {("Phone", "Core"), ("Desktop", "Core"), ("Tools", "App")}
        self.assertEqual(list(named.imports("tools/Sources/App/App.swift", ("Tools", "App"), "import Core\n", known)), [])


class BuildGraphTest(unittest.TestCase):
    def test_two_packages_keep_targets_of_the_same_name_apart(self):
        files = {
            **PACKAGES,
            "ios/Sources/App/App.swift": "import Core\n",
            "ios/Sources/Core/Core.swift": "",
            "mac/Sources/App/App.swift": "import Core\n",
            "mac/Sources/Core/Core.swift": "",
        }

        class Source:
            def files(self, rev, root):
                return [p for p in files if root == "." or p.startswith(root + "/")]

            def read_all(self, rev, paths):
                return {p: files[p] for p in paths}

        graph = build_graph(Source(), languages.selector(languages.load()), "HEAD", ".")
        self.assertEqual(set(graph.files.values()), {
            ("Phone", "App"), ("Phone", "Core"), ("Desktop", "App"), ("Desktop", "Core"),
        })
        self.assertEqual(set(graph.edges), {
            (("Phone", "App"), ("Phone", "Core")),
            (("Desktop", "App"), ("Desktop", "Core")),
        })


if __name__ == "__main__":
    unittest.main()
