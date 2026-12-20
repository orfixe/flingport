# Template: tools/package_manifests.py fills ${VERSION} and the zip's SHA-256 from the release's
# signed SHA256SUMS.txt and writes Casks/flingport.rb for a tap of our own (orfixe/homebrew-tap),
# see docs/packages.md. Not for homebrew/cask: the app is signed ad hoc, not notarized.
# The cask runs the release's own installer script (macos/install.sh, inside the zip): it checks
# the app against the signed SHA256SUMS.txt and installs it to ~/Applications/Flingport.app,
# exactly like "Flingport Installer.app". FLING_PORT_NO_BREW: no Homebrew call from inside brew.
cask "flingport" do
  version "${VERSION}"
  sha256 "${SHA256:Flingport-${VERSION}-mac.zip}"

  url "https://github.com/orfixe/flingport/releases/download/v#{version}/Flingport-#{version}-mac.zip"
  name "Flingport"
  desc "TV remote and casting for Chromecast, Google TV, Android TV and smart TVs"
  homepage "https://github.com/orfixe/flingport"

  livecheck do
    url :url
    strategy :github_latest
  end

  depends_on macos: ">= :sonoma"

  installer script: {
    executable: "/usr/bin/env",
    args:       [
      "FLING_PORT_TAG=v#{version}",
      "FLING_PORT_BUNDLED=#{staged_path}/Flingport Installer.app/Contents/Resources/Flingport.app.zip",
      "FLING_PORT_NO_BREW=1",
      "FLING_PORT_NO_LAUNCH=1",
      "/bin/bash",
      "#{staged_path}/Flingport Installer.app/Contents/Resources/install.sh",
    ],
  }

  uninstall quit:   "app.orfixe.flingport",
            delete: "~/Applications/Flingport.app"

  # the files macos/uninstall.sh removes (its Keychain items are left: uninstall.sh removes those);
  # screenshots in ~/Pictures/Fling and adb's own key stay
  zap trash: [
    "~/Applications/Fling Port.app",
    "~/Library/Application Support/Fling Port",
    "~/Library/Application Support/Fling",
    "~/Library/Caches/Fling Port",
    "~/Library/Caches/app.orfixe.flingport",
    "~/Library/HTTPStorages/app.orfixe.flingport",
    "~/Library/HTTPStorages/app.orfixe.flingport.binarycookies",
    "~/Library/WebKit/app.orfixe.flingport",
    "~/Library/Saved Application State/app.orfixe.flingport.savedState",
    "~/Library/Preferences/app.orfixe.flingport.plist",
    "~/Library/Logs/Fling Port",
    "~/Library/Logs/Fling.log",
    "~/Library/Logs/Fling.log.1",
  ]

  caveats <<~EOS
    Flingport is installed to ~/Applications/Flingport.app after its signature is checked
    against the release's signed SHA256SUMS.txt. It is signed ad hoc, not notarized by Apple.
  EOS
end
