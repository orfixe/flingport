// SPDX-License-Identifier: MIT
// Copyright (c) 2026 orfixe and the Fling port contributors
// Port of Fling by Damion Rashford and Tatiana, with their permission - see CREDITS.md and NOTICE
package app.fling;

import java.util.ArrayList;
import java.util.List;

/** Infrared remote control: the common TV protocols as on/off timings, and a table of TV
 *  brands' key codes. Plain Java, no Android: test/IrCheck.java runs it on a JVM.
 *
 *  A pattern is what ConsumerIrManager.transmit() takes: microseconds, carrier on / off / on …,
 *  starting with "on"; every pattern here ends with the pause up to the next frame, so sending
 *  patterns one after another gives the protocol's own repeat rate.
 *
 *  The encoders follow the public descriptions of the protocols:
 *    NEC         38 kHz  9 ms + 4.5 ms, address, ~address (or 16-bit address), command, ~command,
 *                        LSB first, pulse distance 562 / 1687 us; a held key sends 9 ms + 2.25 ms
 *                        "repeat" frames every 108 ms
 *    Samsung32   38 kHz  4.5 ms + 4.5 ms, address twice, command, ~command, the NEC bit times
 *    Sony SIRC   40 kHz  2.4 ms start, pulse width 1200 / 600 us, 7 command bits + 5 (12-bit),
 *                        8 (15-bit) or 5 + 8 (20-bit) address bits, LSB first, at least 3 frames
 *                        45 ms apart
 *    RC5         36 kHz  Manchester, 889 us half bits, 2 start bits (the 2nd is the inverted
 *                        7th command bit), toggle, 5 address + 6 command bits, MSB first
 *    RC6 mode 0  36 kHz  444 us units, 6 + 2 leader, start bit, mode 000, double-width toggle,
 *                        8 address + 8 command bits, MSB first (Manchester, opposite to RC5)
 *    Kaseikyo    37 kHz  Panasonic's 48 bits: 3456 + 1728 us, maker 0x2002, device, sub-device,
 *                        function, XOR of the three; LSB first, pulse distance 432 / 1296 us
 *    RCA         38 kHz  4 ms + 4 ms, 4 address + 8 command bits, then both inverted; LSB first,
 *                        pulse distance 1000 (0) / 2000 (1) us after a 500 us mark
 *    Sharp       38 kHz  no leader; 5 address + 8 command bits + "1 0", LSB first, pulse distance
 *                        680 / 1680 us after a 320 us mark; then the same again with the command
 *                        and the two last bits inverted
 *    Xiaomi      37 kHz  Mi TV's 20 bits, two per symbol: 1 ms + 0.59 ms leader, 588 us marks,
 *                        spaces of 588 / 882 / 1176 / 1470 us for 00 / 01 / 10 / 11; device,
 *                        function and a 4-bit XOR of their nibbles, MSB first, a frame per 30 ms */
final class IrProto {
    private IrProto() {}

    // ------------------------------------------------------------ keys

    static final int POWER = 0, VOL_UP = 1, VOL_DOWN = 2, MUTE = 3, CH_UP = 4, CH_DOWN = 5,
            UP = 6, DOWN = 7, LEFT = 8, RIGHT = 9, OK = 10, BACK = 11, HOME = 12, MENU = 13, SOURCE = 14,
            DIGIT_0 = 15 /* … DIGIT_0 + 9 */, PLAY = 25, PAUSE = 26, KEYS = 27;

    static final int NEC = 0, SAMSUNG = 1, SONY = 2, RC5 = 3, RC6 = 4, PANASONIC = 5, RCA = 6, SHARP = 7, XIAOMI = 8;
    private static final String[] PROTO = {"NEC", "SAMSUNG", "SONY", "RC5", "RC6", "PANASONIC", "RCA", "SHARP", "XIAOMI"};
    private static final int[] HZ = {38000, 38000, 40000, 36000, 36000, 37000, 38000, 38000, 37000};

    // ------------------------------------------------------------ the brands' codes
    //
    // One line per code set: brand, protocol, address, then the command of every key (hex) in
    // this order — "--" where the set has no such key, "aaaa:cc" for a key with its own address:
    //   power vol+ vol- mute ch+ ch-  up down left right ok  back home menu source
    //   0 1 2 3 4 5 6 7 8 9  play pause
    // Several lines of one brand are its variants ("Sharp 1", "Sharp 2" …), the most common first.
    // Addresses: NEC below 0x100 is the classic 8-bit address (sent with its inverse), above it
    // the 16-bit one, first byte in the low half; Sony above 0x1F is a 15-bit frame; Panasonic is
    // sub-device << 8 | device.
    private static final String[][] TABLE = {
        // Samsung: Samsung32, address 07 (every Samsung TV since about 2000)
        {"Samsung", "SAMSUNG", "07",
            "02 07 0B 0F 12 10  60 61 65 62 68  58 79 1A 01  11 04 05 06 08 09 0A 0C 0D 0E  47 4A"},
        // LG: NEC, address 04
        {"LG", "NEC", "04",
            "08 02 03 09 00 01  40 41 07 06 44  28 7C 43 0B  10 11 12 13 14 15 16 17 18 19  B0 BA"},
        // Sony: SIRC 12-bit, device 01; Back and the player keys are 15-bit, device 97
        {"Sony", "SONY", "01",
            "15 12 13 14 10 11  74 75 34 33 65  97:23 60 -- 25  09 00 01 02 03 04 05 06 07 08  97:1A 97:19"},
        // Philips 1: RC6 mode 0, system 00 (flat TVs)
        {"Philips", "RC6", "00",
            "0C 10 11 0D 20 21  58 59 5A 5B 5C  0A 54 57 38  00 01 02 03 04 05 06 07 08 09  2C 30"},
        // Philips 2: RC5, system 00 (older TVs); the menu keys are extended RC5 commands (64+)
        {"Philips", "RC5", "00",
            "0C 10 11 0D 20 21  50 51 55 56 57  -- -- 52 38  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Panasonic: Kaseikyo, device 80 sub-device 00; Home and the player keys sub-device 09
        {"Panasonic", "PANASONIC", "0080",
            "3D 20 21 32 34 35  4A 4B 4E 4F 49  D4 0980:95 52 05  19 10 11 12 13 14 15 16 17 18  0980:C0 0980:C1"},
        // Xiaomi / Mi TV: Xiaomi's 20-bit code, device 86; Power is device 3C
        {"Xiaomi", "XIAOMI", "86",
            "3C:CC 0E 0F A1 AA AB  05 06 0B 0C 0D  07 08 04 01  CA C1 C2 C3 C4 C5 C6 C7 C8 C9  -- --"},
        // TCL 1: RCA, address F (TCL's own remotes, Android / Google TV models)
        {"TCL", "RCA", "0F",
            "54 F4 74 FC B4 34  9A 1A 6A EA 2F  E4 10 37 C5  0C 8C 4C CC 2C AC 6C EC 1C 9C  A8 98"},
        // TCL 2: NEC, 16-bit address EA C7 (TCL Roku TV)
        {"TCL", "NEC", "C7EA",
            "17 0F 10 20 -- --  19 33 1E 2D 2A  66 03 61 --  -- -- -- -- -- -- -- -- -- --  4C --"},
        // Hisense 1: NEC, 16-bit address 00 BF (most models)
        {"Hisense", "NEC", "BF00",
            "0D 44 43 0E 4A 4B  16 17 19 18 15  48 20 14 12  00 01 02 03 04 05 06 07 08 09  A8 A9"},
        // Hisense 2: NEC, address 04 (American models)
        {"Hisense", "NEC", "04",
            "08 02 03 09 00 01  56 57 58 59 5A  04 4A 43 0B  10 11 12 13 14 15 16 17 18 19  42 41"},
        // Sharp 1: Sharp protocol, address 01 (Aquos, America / Asia); Home and the player keys address 11
        {"Sharp", "SHARP", "01",
            "16 14 15 17 11 12  57 58 F5 F6 F7  F3 11:27 20 13  0A 01 02 03 04 05 06 07 08 09  11:C2 11:CD"},
        // Sharp 2: Sharp protocol, address 01 (Aquos, Europe: other menu keys)
        {"Sharp", "SHARP", "01",
            "16 14 15 17 11 12  57 20 D7 D8 52  E4 -- 11:C6 13  0A 01 02 03 04 05 06 07 08 09  -- --"},
        // Sharp 3: NEC, 16-bit address 00 7F (newer European Aquos); Back is its Exit key
        {"Sharp", "NEC", "7F00",
            "0A 1E 5F 50 1F 5C  5E 56 5B 58 5A  4E -- 57 53  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Toshiba 1: NEC, address 40
        {"Toshiba", "NEC", "40",
            "12 1A 1E 10 1B 1F  19 1D 42 40 21  64 -- 5B 14  00 01 02 03 04 05 06 07 08 09  67 6A"},
        // Toshiba 2: NEC, 16-bit address 02 7D (Toshiba Fire TV)
        {"Toshiba", "NEC", "7D02",
            "46 0C 19 4C 0F 5A  48 4D 4E 49 4A  0D 9F 45 --  -- -- -- -- -- -- -- -- -- --  5B --"},
        // Toshiba 3: RC5, system 01 (European models)
        {"Toshiba", "RC5", "01",
            "0C 10 11 0D 20 21  14 13 15 16 35  0A 2E 30 --  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Haier 1: NEC, address 00 (Haier's own LED TV remotes); Back is its Exit key, Mute is
        // the one key of that remote left after all the named ones
        {"Haier", "NEC", "00",
            "10 00 03 02 15 19  09 1D 0A 08 0B  04 -- 06 0D  1B 0E 0F 0C 12 13 01 16 17 14  -- --"},
        // Haier 2: NEC, address 04 (American models); Back is its Exit key
        {"Haier", "NEC", "04",
            "08 02 03 09 00 01  40 41 07 06 44  5B -- 43 0B  10 11 12 13 14 15 16 17 18 19  B0 --"},

        // From here on: sets taken from Flipper-IRDB's TVs (CC0). A set is there only when its
        // Power code was recorded from at least two remotes, and each key only when two of those
        // remotes agree on it. "Same codes" are other brands whose remotes send the same Power.
        // Samsung: Samsung32, address 07 (12 remotes)
        {"Samsung", "SAMSUNG", "07",
            "E6 07 0B 0F 12 10  60 61 65 62 68  58 79 1A 01  11 04 05 06 08 09 0A 0C 0D 0E  47 4A"},
        // Philips: NEC, address C7EA (9 remotes; same codes: Onn, RCA, Sanyo, TCL)
        {"Philips", "NEC", "C7EA",
            "17 0F 10 20 -- --  19 33 1E 2D 2A  66 -- 03 --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Sharp: NEC, address 04 (54 remotes; same codes: GuestTek, Haier, Hisense, LG …)
        {"Sharp", "NEC", "04",
            "08 02 03 09 -- --  56 57 58 59 5A  04 43 -- --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Akai: NEC, address 7201 (3 remotes; same codes: Bauhn)
        {"Akai", "NEC", "7201",
            "1E 0A 06 5C 48 44  03 5E 02 40 5F  18 -- 1C 07  13 1A 1F 58 16 1B 54 12 17 50  -- --"},
        // Amazon: NEC, address 7D02 (14 remotes; same codes: AmazonBasics, Bolva, Dual, Element …)
        {"Amazon", "NEC", "7D02",
            "46 0C 19 4C 0F 5A  48 4D 4E 49 4A  0D 9F 45 --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // AmazonBasics: NEC, address 7D02 (14 remotes; same codes: Amazon, Bolva, Dual, Element …)
        {"AmazonBasics", "NEC", "7D02",
            "46 0C 19 4C -- --  48 4D 4E 49 4A  -- 9F -- --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // AWA: NEC, address DF00 (2 remotes; same codes: BBK)
        {"AWA", "NEC", "DF00",
            "1C 4B 4F 08 09 05  1A 48 47 07 06  -- -- 18 17  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Baird: NEC, address 01 (5 remotes; same codes: Cranker, Nevir, Sweex, Westinghouse)
        {"Baird", "NEC", "01",
            "10 0E 0F 17 0C 0D  19 1A 1B 1C 1D  16 -- 15 12  -- 01 02 03 04 05 06 07 08 09  -- --"},
        // Bauhn: NEC, address 7201 (3 remotes; same codes: Akai)
        {"Bauhn", "NEC", "7201",
            "1E 0A 06 5C 48 44  03 5E 02 40 5F  18 -- 1C 07  13 1A 1F 58 16 1B 54 12 17 50  -- --"},
        // BBK: NEC, address DF00 (2 remotes; same codes: AWA)
        {"BBK", "NEC", "DF00",
            "1C 4B 4F 08 09 05  1A 48 47 07 06  -- -- 18 17  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Bolva: NEC, address 7D02 (14 remotes; same codes: Amazon, AmazonBasics, Dual, Element …)
        {"Bolva", "NEC", "7D02",
            "46 0C 19 4C 0F 5A  48 4D 4E 49 4A  16 -- 45 4B  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Boulanger: RCA, address 0F (11 remotes; same codes: EssentielB, Ffalcon, RCA, TCL …)
        {"Boulanger", "RCA", "0F",
            "54 F4 74 FC B4 34  9A 1A 6A EA 2F  -- -- -- --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Bush: RC5, address 01 (16 remotes; same codes: ContinentalEdison, Digihome, EdenWood, Finlux …)
        {"Bush", "RC5", "01",
            "0C 10 11 0D 20 21  14 13 15 16 35  0A -- -- 38  00 01 02 03 04 05 06 07 08 09  19 31"},
        // Crown: NEC, address 20 (6 remotes; same codes: Elements, Erisson, Furrion, RCA …)
        {"Crown", "NEC", "20",
            "52 02 09 53 03 41  47 4D 49 4B 4A  -- -- -- --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Denver: NEC, address 7F00 (5 remotes; same codes: Apex, Blaupunkt, Sharp)
        {"Denver", "NEC", "7F00",
            "0A 1E 5F 50 1F 5C  5E 56 5B 58 5A  4E -- -- --  1A -- 06 -- -- 07 -- -- 02 --  -- --"},
        // Devant: NEC, address BF00 (8 remotes; same codes: Hisense)
        {"Devant", "NEC", "BF00",
            "0D 44 43 0E -- --  16 17 19 18 15  48 -- -- --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Digihome: RC5, address 01 (16 remotes; same codes: Bush, ContinentalEdison, EdenWood, Finlux …)
        {"Digihome", "RC5", "01",
            "0C 10 11 0D 20 21  14 13 15 16 35  -- -- -- --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Dynex: NEC, address 0586 (8 remotes; same codes: Hisense, Insignia, RCA)
        {"Dynex", "NEC", "0586",
            "0F 0C 0D 0E 0A 0B  42 43 16 15 18  1B -- 14 1D  09 00 01 02 03 04 05 06 07 08  -- --"},
        // Dyon: NEC, address 4040 (2 remotes; same codes: Wbox)
        {"Dyon", "NEC", "4040",
            "0A 15 1C 0F -- --  0B 0E 10 11 0D  -- -- -- --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Element: NEC, address 7D02 (14 remotes; same codes: Amazon, AmazonBasics, Bolva, Dual …)
        {"Element", "NEC", "7D02",
            "46 0C 19 4C 0F 5A  48 4D 4E 49 4A  16 -- 45 4B  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Elements: NEC, address 20 (6 remotes; same codes: Crown, Erisson, Furrion, RCA …)
        {"Elements", "NEC", "20",
            "52 02 09 53 03 41  47 4D 49 4B 4A  0A -- -- 4E  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Emerson: NEC, address E084 (3 remotes; same codes: Funai)
        {"Emerson", "NEC", "E084",
            "20 60 61 64 50 51  73 74 76 75 77  78 -- 70 40  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Emerson: NEC, address 2287 (2 remotes; same codes: Magnavox)
        {"Emerson", "NEC", "2287",
            "E0 F0 F1 F3 D0 C8  F6 F7 C7 C6 CD  73 -- EF --  E9 DF E1 E2 E3 E4 E5 E6 E7 E8  5E --"},
        // Enseo: NEC, address 6E (2 remotes)
        {"Enseo", "NEC", "6E",
            "02 06 0C 04 08 0E  07 0D 09 0B 0A  3A -- 18 37  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Erisson: NEC, address 20 (6 remotes; same codes: Crown, Elements, Furrion, RCA …)
        {"Erisson", "NEC", "20",
            "52 02 09 53 03 41  47 4D 49 4B 4A  0A 40 06 4E  1B 00 10 11 13 14 15 17 18 19  -- --"},
        // EssentielB: RCA, address 0F (11 remotes; same codes: Boulanger, Ffalcon, RCA, TCL …)
        {"EssentielB", "RCA", "0F",
            "54 F4 74 FC B4 34  9A 1A 6A EA 2F  -- -- -- --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Ffalcon: RCA, address 0F (11 remotes; same codes: Boulanger, EssentielB, RCA, TCL …)
        {"Ffalcon", "RCA", "0F",
            "54 F4 74 FC B4 34  9A 1A 6A EA 2F  E4 10 F3 C5  0C 8C 4C CC 2C AC 6C EC 1C 9C  A8 98"},
        // Finlux: RC5, address 01 (16 remotes; same codes: Bush, ContinentalEdison, Digihome, EdenWood …)
        {"Finlux", "RC5", "01",
            "0C 10 11 0D 20 21  14 13 15 16 35  0A 30 -- 38  00 01 02 -- 04 05 06 07 08 09  19 31"},
        // Funai: NEC, address E084 (3 remotes; same codes: Emerson)
        {"Funai", "NEC", "E084",
            "20 60 61 64 50 51  73 74 76 75 77  -- -- 70 --  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Furrion: NEC, address 20 (6 remotes; same codes: Crown, Elements, Erisson, RCA …)
        {"Furrion", "NEC", "20",
            "52 03 41 53 -- --  47 4D 49 4B 4A  0A -- 06 40  1B 00 10 11 13 14 15 17 18 19  -- --"},
        // Gogen: RC5, address 01 (16 remotes; same codes: Bush, ContinentalEdison, Digihome, EdenWood …)
        {"Gogen", "RC5", "01",
            "0C 10 11 0D 20 21  14 13 15 16 35  0A -- 30 38  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Grandin: NEC, address 40 (12 remotes; same codes: Kogan, Oky, Strong, Supra …)
        {"Grandin", "NEC", "40",
            "12 1A 1E 10 1B 1F  19 1D 46 47 0A  44 -- -- 14  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Grundig: RC5, address 00 (14 remotes; same codes: Crown, Kendo, Magnavox, PDi …)
        {"Grundig", "RC5", "00",
            "0C 10 11 0D 20 21  16 17 13 12 35  -- -- -- 38  -- -- -- -- -- -- -- -- -- --  -- --"},
        // GuestTek: NEC, address 04 (54 remotes; same codes: Haier, Hisense, LG, Sharp …)
        {"GuestTek", "NEC", "04",
            "08 02 03 09 00 01  40 41 07 06 44  28 -- 0C 0B  10 11 12 13 14 15 16 17 18 19  B0 BA"},
        // Hitachi: RC5, address 03 (4 remotes)
        {"Hitachi", "RC5", "03",
            "0C 10 11 0D 20 21  14 13 15 16 35  0A 30 -- 38  00 01 02 03 04 05 06 07 08 09  19 31"},
        // Insignia: NEC, address 0586 (8 remotes; same codes: Dynex, Hisense, RCA)
        {"Insignia", "NEC", "0586",
            "0F 0C 0D 0E 0A 0B  42 43 16 15 18  1B -- 14 1D  09 00 01 02 03 04 05 06 07 08  -- --"},
        // JVC: RC5, address 01 (16 remotes; same codes: Bush, ContinentalEdison, Digihome, EdenWood …)
        {"JVC", "RC5", "01",
            "0C 10 11 0D 20 21  14 13 15 16 35  0A 2E 30 --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // JVC: Samsung32, address 0E (3 remotes; same codes: PrismPlus, Strong)
        {"JVC", "SAMSUNG", "0E",
            "0C 14 15 0D 12 13  42 43 44 45 46  -- 78 11 0F  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Kogan: NEC, address 40 (12 remotes; same codes: Grandin, Oky, Strong, Supra …)
        {"Kogan", "NEC", "40",
            "12 1A 1E 10 1B 1F  19 1D 46 47 89  40 -- 5B 0F  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Magnavox: NEC, address 2287 (2 remotes; same codes: Emerson)
        {"Magnavox", "NEC", "2287",
            "E0 F0 F1 F3 D0 C8  F6 F7 C7 C6 CD  73 -- EF --  E9 DF E1 E2 E3 E4 E5 E6 E7 E8  5E --"},
        // Manta: NEC, address A0 (3 remotes; same codes: RCA)
        {"Manta", "NEC", "A0",
            "5F 40 5D 1C 03 1F  59 51 56 14 55  10 -- 13 1A  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Medion: RC5, address 01 (16 remotes; same codes: Bush, ContinentalEdison, Digihome, EdenWood …)
        {"Medion", "RC5", "01",
            "0C 10 11 0D 20 21  14 13 15 16 35  0A 2E 30 38  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Neo: NEC, address 7F00 (5 remotes; same codes: ContinentalEdison, Elitelux, Platinum, Telefunken)
        {"Neo", "NEC", "7F00",
            "15 1B 1A 16 19 18  0C 0D 0F 0E 10  13 -- 11 12  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Nevir: NEC, address 01 (5 remotes; same codes: Baird, Cranker, Sweex, Westinghouse)
        {"Nevir", "NEC", "01",
            "10 0E 0F 17 0C 0D  19 1A 1B 1C 1D  16 -- 15 12  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Onn: NEC, address C7EA (9 remotes; same codes: Philips, RCA, Sanyo, TCL)
        {"Onn", "NEC", "C7EA",
            "17 0F 10 20 -- --  19 33 1E 2D 2A  66 -- 03 --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Platinum: NEC, address 7F00 (5 remotes; same codes: ContinentalEdison, Elitelux, Neo, Telefunken)
        {"Platinum", "NEC", "7F00",
            "15 1B 1A 16 19 18  0C 0D 0F 0E 10  13 -- 11 12  00 01 02 03 04 05 06 07 08 09  -- --"},
        // PrismPlus: Samsung32, address 0E (3 remotes; same codes: JVC, Strong)
        {"PrismPlus", "SAMSUNG", "0E",
            "0C 14 15 0D -- --  42 43 44 45 46  -- 78 11 --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // RCA: NEC, address 0586 (8 remotes; same codes: Dynex, Hisense, Insignia)
        {"RCA", "NEC", "0586",
            "0F 0C 0D 0E 0A 0B  42 43 16 15 18  -- -- 14 1D  09 00 01 02 03 04 05 06 07 08  -- --"},
        // RCA: NEC, address A0 (3 remotes; same codes: Manta)
        {"RCA", "NEC", "A0",
            "5F 40 5D 1C 03 1F  59 51 56 14 55  10 -- 13 1A  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Sankey: NEC, address 20 (6 remotes; same codes: Crown, Elements, Erisson, Furrion …)
        {"Sankey", "NEC", "20",
            "52 02 09 53 03 41  47 4D 49 4B 4A  0A 40 06 4E  1B 00 10 11 13 14 15 17 18 19  -- --"},
        // Sanyo: NEC, address C7EA (9 remotes; same codes: Onn, Philips, RCA, TCL)
        {"Sanyo", "NEC", "C7EA",
            "17 0F 10 20 -- --  19 33 1E 2D 2A  66 03 -- --  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Sanyo: NEC, address 38 (3 remotes)
        {"Sanyo", "NEC", "38",
            "12 0E 0F 18 0A 0B  4E 4F 1F 1E 54  53 -- 17 13  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Sceptre: Sony SIRC, address 01 (28 remotes; same codes: Sony)
        {"Sceptre", "SONY", "01",
            "15 12 13 14 10 11  74 75 34 33 0B  16 -- 60 25  09 00 01 02 03 04 05 06 07 08  -- --"},
        // SkyVue: NEC, address 04 (54 remotes; same codes: GuestTek, Haier, Hisense, LG …)
        {"SkyVue", "NEC", "04",
            "08 02 03 09 00 01  40 41 07 06 44  28 7C 43 --  10 11 12 13 14 15 16 17 18 19  -- --"},
        // Soniq: NEC, address DD72 (3 remotes)
        {"Soniq", "NEC", "DD72",
            "0E 49 43 1A 51 4D  44 1D 1C 48 5C  -- -- 03 1E  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Supra: NEC, address 40 (12 remotes; same codes: Grandin, Kogan, Oky, Strong …)
        {"Supra", "NEC", "40",
            "12 1A 1E 10 1B 1F  19 1D 46 47 0A  44 -- 5B 14  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Technika: RC5, address 01 (16 remotes; same codes: Bush, ContinentalEdison, Digihome, EdenWood …)
        {"Technika", "RC5", "01",
            "0C 10 11 0D 20 21  14 13 15 16 35  0A -- 30 38  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Telefunken: RC5, address 01 (16 remotes; same codes: Bush, ContinentalEdison, Digihome, EdenWood …)
        {"Telefunken", "RC5", "01",
            "0C 10 11 0D 20 21  14 13 15 16 35  0A 30 30 38  00 01 02 03 04 05 06 07 08 09  19 31"},
        // Telefunken: NEC, address 7D02 (14 remotes; same codes: Amazon, AmazonBasics, Bolva, Dual …)
        {"Telefunken", "NEC", "7D02",
            "46 0C 19 4C 0F 5A  48 4D 4E 49 4A  0D -- 45 4B  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Telefunken: NEC, address 7F00 (5 remotes; same codes: ContinentalEdison, Elitelux, Neo, Platinum)
        {"Telefunken", "NEC", "7F00",
            "15 1B 1A 16 19 18  0C 0D 0F 0E 10  13 -- 11 12  00 01 02 03 04 05 06 07 08 09  -- --"},
        // Thomson: RCA, address 0F (11 remotes; same codes: Boulanger, EssentielB, Ffalcon, RCA …)
        {"Thomson", "RCA", "0F",
            "54 F4 74 FC B4 34  9A 1A 6A EA 2F  E4 -- 10 C5  0C 8C 4C CC 2C AC 6C EC 1C 9C  -- --"},
        // Vizio: NEC, address 04 (54 remotes; same codes: GuestTek, Haier, Hisense, LG …)
        {"Vizio", "NEC", "04",
            "08 02 03 09 00 01  45 46 47 48 44  4A 2D 4F 2F  10 11 12 13 14 15 16 17 18 19  33 37"},
        // Waltham: RC5, address 00 (14 remotes; same codes: Crown, Grundig, Kendo, Magnavox …)
        {"Waltham", "RC5", "00",
            "0C 10 11 0D 20 21  16 17 13 12 35  -- -- -- 38  -- -- -- -- -- -- -- -- -- --  -- --"},
        // Wbox: NEC, address 4040 (2 remotes; same codes: Dyon)
        {"Wbox", "NEC", "4040",
            "0A 15 1C 0F -- --  0B 0E 10 11 0D  -- -- -- --  -- -- -- -- -- -- -- -- -- --  -- --"},
    };

    private static final int OWN = 1 << 30;                       // the key carries its own address

    /** One code set of a brand. */
    static final class Set {
        final String brand;
        final int variant, of;                                    // "Sharp 2" of 3
        final int proto, addr;
        private final int[] codes;

        Set(String brand, int variant, int of, int proto, int addr, int[] codes) {
            this.brand = brand; this.variant = variant; this.of = of;
            this.proto = proto; this.addr = addr; this.codes = codes;
        }

        /** "Samsung", or "Sharp 2" when the brand has several sets. */
        String label() { return of > 1 ? brand + " " + variant : brand; }

        /** The key's code, or -1; Home falls back to Menu on TVs without a Home key. */
        int code(int key) {
            if (key < 0 || key >= KEYS) return -1;
            int c = codes[key];
            return c < 0 && key == HOME ? codes[MENU] : c;
        }

        boolean has(int key) { return code(key) >= 0; }
    }

    private static final List<Set> SETS = new ArrayList<>();

    static {
        for (int i = 0; i < TABLE.length; i++) {
            String[] t = TABLE[i];
            int variant = 1, of = 0;
            for (int k = 0; k < TABLE.length; k++) {
                if (!TABLE[k][0].equals(t[0])) continue;
                of++;
                if (k < i) variant++;
            }
            int proto = 0;
            while (!PROTO[proto].equals(t[1])) proto++;
            String[] c = t[3].trim().split("\\s+");
            if (c.length != KEYS) throw new IllegalStateException(t[0] + ": " + c.length + " keys");
            int[] codes = new int[KEYS];
            for (int k = 0; k < KEYS; k++) {
                int colon = c[k].indexOf(':');
                codes[k] = c[k].equals("--") ? -1
                        : colon < 0 ? Integer.parseInt(c[k], 16)
                        : OWN | Integer.parseInt(c[k].substring(0, colon), 16) << 8 | Integer.parseInt(c[k].substring(colon + 1), 16);
            }
            SETS.add(new Set(t[0], variant, of, proto, Integer.parseInt(t[2], 16), codes));
        }
    }

    /** The brands, in the table's order. */
    static List<String> brands() {
        List<String> out = new ArrayList<>();
        for (Set s : SETS) if (!out.contains(s.brand)) out.add(s.brand);
        return out;
    }

    /** A brand's code set by its number (1 …), or null. */
    static Set set(String brand, int variant) {
        for (Set s : SETS) if (s.brand.equals(brand) && s.variant == variant) return s;
        return null;
    }

    /** How many code sets the brand has. */
    static int variants(String brand) {
        Set s = set(brand, 1);
        return s == null ? 0 : s.of;
    }

    // ------------------------------------------------------------ a key as a signal

    /** What to transmit for one key: `first` when it is pressed (`sends` times in a row at
     *  least), then `again` for as long as it is held. */
    static final class Signal {
        final int hz, sends;
        final int[] first, again;
        Signal(int hz, int[] first, int[] again, int sends) { this.hz = hz; this.first = first; this.again = again; this.sends = sends; }
    }

    /** The key in this set's protocol, or null when the set has no such key. `toggle` is the
     *  RC5 / RC6 toggle bit: it changes with every new press and stays while a key is held. */
    static Signal signal(Set s, int key, boolean toggle) {
        int c = s.code(key);
        if (c < 0) return null;
        int addr = (c & OWN) != 0 ? c >> 8 & 0xFFFF : s.addr, cmd = c & 0xFF;
        int hz = HZ[s.proto];
        int[] p;
        switch (s.proto) {
            case NEC: return new Signal(hz, nec(addr, cmd), necRepeat(), 1);
            case SAMSUNG: p = samsung(addr, cmd); return new Signal(hz, p, p, 1);
            case SONY: p = sony(addr > 0x1F ? 15 : 12, addr, cmd, 0); return new Signal(hz, p, p, 3);
            case RC5: p = rc5(addr, cmd, toggle); return new Signal(hz, p, p, 1);
            case RC6: p = rc6(addr, cmd, toggle); return new Signal(hz, p, p, 1);
            case PANASONIC: p = panasonic(addr & 0xFF, addr >> 8, cmd); return new Signal(hz, p, p, 1);
            case RCA: p = rca(addr, cmd); return new Signal(hz, p, p, 1);
            case SHARP: p = sharp(addr, cmd); return new Signal(hz, p, p, 1);
            default: p = xiaomi(addr, cmd); return new Signal(hz, p, p, 2);   // the remote itself never sends one frame alone
        }
    }

    // ------------------------------------------------------------ encoders

    /** Carrier on / off times in a row; equal neighbours merge (Manchester codes need that). */
    private static final class Wave {
        private int[] a = new int[160];
        private int n, total;

        void mark(int us) { add(us, true); }
        void space(int us) { if (n > 0) add(us, false); }          // nothing to leave out before the first mark

        private void add(int us, boolean on) {
            total += us;
            if ((n & 1) == (on ? 1 : 0)) { a[n - 1] += us; return; }   // the same state goes on
            if (n == a.length) a = java.util.Arrays.copyOf(a, n * 2);
            a[n++] = us;
        }

        /** Pulse distance: a mark, then a short or a long space. */
        void bit(boolean one, int mark, int zero, int oneSpace) { mark(mark); space(one ? oneSpace : zero); }

        void bitsLsb(int value, int count, int mark, int zero, int one) {
            for (int i = 0; i < count; i++) bit((value >> i & 1) != 0, mark, zero, one);
        }

        /** Ends the frame: silence until `period` after its start, `minGap` at least. */
        int[] end(int period, int minGap) {
            space(Math.max(minGap, period - total));
            total = 0;                                             // a second frame may follow (Sharp)
            return java.util.Arrays.copyOf(a, n);
        }
    }

    private static final int NEC_UNIT = 562, NEC_ONE = 1687, NEC_PERIOD = 108000;

    /** NEC: `addr` below 0x100 is sent with its inverse, a larger one as two bytes (low first). */
    static int[] nec(int addr, int cmd) {
        Wave w = new Wave();
        w.mark(9000); w.space(4500);
        int lo = addr & 0xFF, hi = addr > 0xFF ? addr >> 8 & 0xFF : ~lo & 0xFF;
        for (int b : new int[]{lo, hi, cmd & 0xFF, ~cmd & 0xFF}) w.bitsLsb(b, 8, NEC_UNIT, NEC_UNIT, NEC_ONE);
        w.mark(NEC_UNIT);
        return w.end(NEC_PERIOD, 20000);
    }

    /** NEC's "the key is still held" frame. */
    static int[] necRepeat() {
        Wave w = new Wave();
        w.mark(9000); w.space(2250); w.mark(NEC_UNIT);
        return w.end(NEC_PERIOD, 20000);
    }

    static int[] samsung(int addr, int cmd) {
        Wave w = new Wave();
        w.mark(4500); w.space(4500);
        for (int b : new int[]{addr & 0xFF, addr & 0xFF, cmd & 0xFF, ~cmd & 0xFF}) w.bitsLsb(b, 8, NEC_UNIT, NEC_UNIT, NEC_ONE);
        w.mark(NEC_UNIT);
        return w.end(NEC_PERIOD, 20000);
    }

    /** Sony SIRC, one frame of 12, 15 or 20 bits (`ext` only in the 20-bit one). */
    static int[] sony(int bits, int addr, int cmd, int ext) {
        Wave w = new Wave();
        w.mark(2400); w.space(600);
        long v = cmd & 0x7F;
        if (bits == 15) v |= (long) (addr & 0xFF) << 7;
        else v |= (long) (addr & 0x1F) << 7;
        if (bits == 20) v |= (long) (ext & 0xFF) << 12;
        for (int i = 0; i < bits; i++) { w.mark((v >> i & 1) != 0 ? 1200 : 600); w.space(600); }
        return w.end(45000, 10000);
    }

    private static final int RC5_HALF = 889;

    static int[] rc5(int addr, int cmd, boolean toggle) {
        Wave w = new Wave();
        int v = 1 << 13 | ((cmd & 0x40) == 0 ? 1 : 0) << 12 | (toggle ? 1 : 0) << 11 | (addr & 0x1F) << 6 | (cmd & 0x3F);
        for (int i = 13; i >= 0; i--) {
            if ((v >> i & 1) != 0) { w.space(RC5_HALF); w.mark(RC5_HALF); }   // 1: off, then on
            else { w.mark(RC5_HALF); w.space(RC5_HALF); }
        }
        return w.end(113778, 20000);                               // a frame every 64 bit times
    }

    private static final int RC6_UNIT = 444;

    static int[] rc6(int addr, int cmd, boolean toggle) {
        Wave w = new Wave();
        w.mark(6 * RC6_UNIT); w.space(2 * RC6_UNIT);
        rc6bit(w, true, 1);                                        // start
        for (int i = 0; i < 3; i++) rc6bit(w, false, 1);            // mode 0
        rc6bit(w, toggle, 2);
        int v = (addr & 0xFF) << 8 | (cmd & 0xFF);
        for (int i = 15; i >= 0; i--) rc6bit(w, (v >> i & 1) != 0, 1);
        return w.end(240 * RC6_UNIT, 20000);
    }

    private static void rc6bit(Wave w, boolean one, int width) {
        if (one) { w.mark(width * RC6_UNIT); w.space(width * RC6_UNIT); }       // 1: on, then off
        else { w.space(width * RC6_UNIT); w.mark(width * RC6_UNIT); }
    }

    /** Panasonic's Kaseikyo frame: maker 0x2002, device, sub-device, function, their XOR. */
    static int[] panasonic(int device, int sub, int function) {
        Wave w = new Wave();
        final int u = 432;
        w.mark(8 * u); w.space(4 * u);
        int[] bytes = {0x02, 0x20, device & 0xFF, sub & 0xFF, function & 0xFF, (device ^ sub ^ function) & 0xFF};
        for (int b : bytes) w.bitsLsb(b, 8, u, u, 3 * u);
        w.mark(u);
        return w.end(130000, 20000);
    }

    static int[] rca(int addr, int cmd) {
        Wave w = new Wave();
        w.mark(4000); w.space(4000);
        w.bitsLsb(addr, 4, 500, 1000, 2000);
        w.bitsLsb(cmd, 8, 500, 1000, 2000);
        w.bitsLsb(~addr, 4, 500, 1000, 2000);
        w.bitsLsb(~cmd, 8, 500, 1000, 2000);
        w.mark(500);
        return w.end(0, 8000);
    }

    /** Sharp: the frame, 40 ms of silence, the frame with the command and check bits inverted. */
    static int[] sharp(int addr, int cmd) {
        Wave w = new Wave();
        for (int half = 0; half < 2; half++) {
            int v = (addr & 0x1F) | ((half == 0 ? cmd : ~cmd) & 0xFF) << 5 | (half == 0 ? 1 : 2) << 13;
            w.bitsLsb(v, 15, 320, 680, 1680);
            w.mark(320);
            if (half == 0) w.space(40000);
        }
        return w.end(0, 40000);
    }

    static int[] xiaomi(int device, int function) {
        Wave w = new Wave();
        final int u = 294;
        w.mark(1000); w.space(2 * u);
        int check = (device >> 4 ^ device ^ function >> 4 ^ function) & 0xF;
        int v = (device & 0xFF) << 12 | (function & 0xFF) << 4 | check;
        for (int i = 18; i >= 0; i -= 2) { w.mark(2 * u); w.space((2 + (v >> i & 3)) * u); }
        w.mark(2 * u);
        return w.end(30000, 8000);
    }
}
