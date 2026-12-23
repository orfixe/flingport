import SwiftUI
import FlingKit

struct OnboardingView: View {
    let missing: [Browser]
    let onRecheck: () async -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 9) {
            Text(tr("FlingPort needs permission"))
                .font(.system(size: 13, weight: .semibold))

            Text(trf("macOS asks separately for each app. FlingPort needs {apps} so it can read the address of your frontmost tab.", ["apps": list]))
                .font(.system(size: 11.5))
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)

            ForEach(missing) { browser in
                HStack(spacing: 6) {
                    Image(systemName: "exclamationmark.circle.fill").foregroundStyle(.orange)
                    Text(browser.displayName)
                }
                .font(.system(size: 12))
            }

            FlowRow {
                // Re-probing is what raises the system consent dialog per app.
                Button(tr("Grant access")) { Task { await onRecheck() } }
                Button(tr("Open Settings")) { PermissionProbe.openAutomationSettings() }
            }
            .font(.system(size: 11.5))
        }
        .padding(14)
        .frame(width: 260)
    }

    private var list: String {
        // port: "A, B and C" in the app's own language
        missing.map(\.displayName).formatted(.list(type: .and).locale(Locale(identifier: Lang.current)))
    }
}
