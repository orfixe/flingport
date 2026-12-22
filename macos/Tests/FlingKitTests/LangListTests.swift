// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
import Foundation
import Testing
@testable import FlingKit

/// Port: the list of interface languages and "As the system".
@Suite struct LangListTests {
    @Test func theListIsInTheOrderOfTheLanguagesOwnNames() {
        let names = LangList.all.map(LangList.native)
        #expect(names == ["Azərbaycanca", "Bahasa Indonesia", "Čeština", "Deutsch", "English", "Español", "Français",
                          "Italiano", "Magyar", "Nederlands", "Oʻzbekcha", "Polski", "Português", "Română", "Svenska",
                          "Tiếng Việt", "Türkçe", "Ελληνικά", "Беларуская", "Кыргызча", "Қазақша", "Русский",
                          "Українська", "Հայերեն", "ქართული", "العربية", "हिन्दी", "ไทย", "中文", "日本語", "한국어"])
    }

    @Test func everyLanguageHasItsOwnNameAndIsThereOnce() {
        #expect(LangList.all.count == 31)
        #expect(Set(LangList.all).count == LangList.all.count)
        #expect(Set(LangList.natives.keys) == Set(LangList.all))
    }

    /// Every picker: "As the system", the Mac's language, English, Russian, the rest by their names.
    @Test func thePickersPutTheSystemEnglishAndRussianFirst() {
        let de = LangList.choices(system: "de")
        #expect(Array(de.prefix(4)) == [nil, "de", "en", "ru"])
        #expect(de.dropFirst(4).map { $0 } == LangList.all.filter { !["de", "en", "ru"].contains($0) }.map { Optional($0) })
        #expect(Array(LangList.choices(system: "ka").prefix(5)) == [nil, "ka", "en", "ru", "az"])
    }

    /// A Mac in English or Russian: that language is not there twice.
    @Test(arguments: ["en", "ru", "de", "ka", "kk", "zh", "xx"])
    func noLanguageIsThereTwice(system: String) {
        let list = LangList.choices(system: system)
        #expect(list.count == LangList.all.count + 1)
        #expect(Set(list.compactMap { $0 }) == Set(LangList.all))
        #expect(list.filter { $0 == nil }.count == 1)
    }

    @Test func onAnEnglishOrRussianMacTheOtherOfTheTwoFollows() {
        #expect(Array(LangList.choices(system: "en").prefix(4)) == [nil, "en", "ru", "az"])
        #expect(Array(LangList.choices(system: "ru").prefix(4)) == [nil, "ru", "en", "az"])
    }

    /// The first run marks "As the system"; the language found is always one of the lines.
    @Test(arguments: [(["ru-CA"], "ru"), (["fi-FI"], "en"), (["fi-FI", "ka-GE"], "ka"), ([], "en"), (["zh-Hant-HK"], "zh")])
    func theLanguageFoundIsAlwaysOneOfTheLines(preferred: [String], expected: String) {
        let found = LangList.resolve(stored: nil, preferred: preferred)
        #expect(found == expected)
        #expect(LangList.choices(system: found).contains(found))
        #expect(LangList.choices(system: found)[1] == found)
    }

    /// Nothing picked on the first run: nothing is stored, and the app still follows the Mac.
    @Test func leftAloneTheFirstRunKeepsFollowingTheSystem() {
        #expect(LangList.saved(nil) == nil)
        #expect(LangList.appleLanguages(stored: nil, system: ["ru-CA"]) == nil)
        #expect(LangList.resolve(stored: nil, preferred: ["de-DE"]) == "de")     // the Mac's language changed later
        #expect(LangList.resolve(stored: "ka", preferred: ["de-DE"]) == "ka")    // one picked on the first run stays
    }

    @Test func theLanguageDecidesNotTheRegion() {
        // a Mac in Russian with Canada as its region, one in English with Russia as its region
        #expect(LangList.system(preferred: ["ru-CA"]) == "ru")
        #expect(LangList.system(preferred: ["en-RU", "ru-RU"]) == "en")
        #expect(LangList.system(preferred: ["de-CH"]) == "de")
        #expect(LangList.system(preferred: ["pt_PT"]) == "pt")
    }

    @Test(arguments: ["zh-Hans", "zh-Hant", "zh-HK", "zh-Hans-CN", "zh-Hant-TW", "zh_TW", "ZH-hant-hk"])
    func everyChineseIsChinese(tag: String) {
        #expect(LangList.fromTag(tag) == "zh")
    }

    @Test func scriptsAndOldCodesAreRead() {
        #expect(LangList.fromTag("uz-Latn-UZ") == "uz")
        #expect(LangList.fromTag("kk-Cyrl-KZ") == "kk")
        #expect(LangList.fromTag("az-Latn-AZ") == "az")
        #expect(LangList.fromTag("in-ID") == "id")     // the old code for Indonesian
        #expect(LangList.fromTag(" ka-GE ") == "ka")
    }

    @Test func onlyTheWholeCodeCounts() {
        #expect(LangList.fromTag("kok-IN") == nil)     // Konkani is not Korean
        #expect(LangList.fromTag("hye") == nil)
        #expect(LangList.fromTag("") == nil)
        #expect(LangList.fromTag(nil) == nil)
        #expect(LangList.fromTag("-") == nil)
    }

    @Test func aLanguageWeLackGivesWayToTheNextPreferredOne() {
        #expect(LangList.system(preferred: ["fi-FI", "de-DE", "ru-RU"]) == "de")
        #expect(LangList.system(preferred: ["fi-FI", "et-EE", "kk-KZ"]) == "kk")
    }

    @Test func withNoneOfThePreferredLanguagesItIsEnglishNotRussian() {
        #expect(LangList.system(preferred: ["fi-FI", "et-EE"]) == "en")
        #expect(LangList.system(preferred: []) == "en")
    }

    @Test func aSavedChoiceWinsOverTheSystem() {
        #expect(LangList.resolve(stored: "ka", preferred: ["ru-RU"]) == "ka")
        #expect(LangList.resolve(stored: nil, preferred: ["ru-RU"]) == "ru")
    }

    @Test(arguments: ["xx", "", "RU", "ru-RU", "system", "auto", "zh-Hans"])
    func aSavedCodeThatIsNotInTheListIsNoChoice(stored: String) {
        #expect(LangList.saved(stored) == nil)
        #expect(LangList.resolve(stored: stored, preferred: ["de-DE"]) == "de")
        #expect(LangList.appleLanguages(stored: stored, system: ["de-DE"]) == nil)
    }

    @Test func aLanguageTakenOutOfTheListFallsBackToTheSystem() {
        let fewer = ["en", "ru"]
        #expect(LangList.saved("de", in: fewer) == nil)
        #expect(LangList.resolve(stored: "de", preferred: ["de-DE", "ru-RU"], in: fewer) == "ru")
    }

    @Test func theChosenLanguageGoesFirstForTheSystemsOwnWindows() {
        #expect(LangList.appleLanguages(stored: "de", system: ["ru-CA", "en-CA"]) == ["de", "ru-CA", "en-CA"])
        #expect(LangList.appleLanguages(stored: "pt", system: []) == ["pt-BR"])
        #expect(LangList.appleLanguages(stored: "zh", system: ["en-US"]) == ["zh-Hans", "en-US"])
    }

    /// The Mac's own kind of the chosen language stays: Traditional Chinese is not turned into
    /// Simplified in the windows macOS draws, nor Portugal's Portuguese into Brazil's.
    @Test func theMacsOwnKindOfTheChosenLanguageIsKept() {
        #expect(LangList.appleLanguages(stored: "ru", system: ["ru-CA", "en-CA"]) == ["ru-CA", "en-CA"])
        #expect(LangList.appleLanguages(stored: "zh", system: ["zh-Hant-HK", "en-US"]) == ["zh-Hant-HK", "en-US"])
        #expect(LangList.appleLanguages(stored: "zh", system: ["en-US", "zh-Hant-TW", "zh-Hans-CN"]) == ["zh-Hant-TW", "zh-Hans-CN", "en-US"])
        #expect(LangList.appleLanguages(stored: "pt", system: ["de-DE", "pt-PT"]) == ["pt-PT", "de-DE"])
    }

    /// macOS has no words for these: asked for, it mixed English, the language's dates and the
    /// Mac's own language in one window. Its windows stay in the Mac's language.
    @Test(arguments: ["kk", "be", "uz", "az", "ka", "hy", "ky"])
    func aLanguageMacOSDoesNotDrawLeavesItsWindowsToTheMac(code: String) {
        #expect(LangList.all.contains(code))
        #expect(LangList.appleLanguages(stored: code, system: ["ru-CA", "en-CA"]) == nil)
        #expect(LangList.appleLanguages(stored: code, system: [code, "ru-RU"]) == nil)
        #expect(LangList.resolve(stored: code, preferred: ["ru-CA"]) == code)   // FlingPort itself is in it
    }

    @Test func asTheSystemKeepsNoListOfItsOwn() {
        #expect(LangList.appleLanguages(stored: nil, system: ["ru-CA"]) == nil)
    }

    /// The trap: the app once wrote [de, ru-CA] as its own list for German. Back on "As the
    /// system" the answer has to come from the Mac's list, not from that one.
    @Test func asTheSystemDoesNotGetStuckOnAnEarlierChoice() {
        let macs = ["ru-CA", "en-CA"]
        let appsOwnEarlier = LangList.appleLanguages(stored: "de", system: macs)!
        #expect(LangList.system(preferred: appsOwnEarlier) == "de")          // why it must not be read
        #expect(LangList.resolve(stored: nil, preferred: macs) == "ru")
        #expect(LangList.appleLanguages(stored: nil, system: macs) == nil)
    }
}
