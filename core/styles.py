#!/usr/bin/env python3
"""The four styles of the easy mode: chords, beats and parts. Change them here, then run this file and build again.
It writes core/styles.h, and the names into web/index.html.

A pattern has 16 steps: x = a hit. Beats: (drum, from which fader zone, pattern), 0 = always, 4 = only at the top. K S H C = kick, snare, hat, clap; small letters = soft hits.
A pitched part: name, sound, chord, how it moves, octaves up, tone from and to, longest note in steps, dirt (4 = just loud enough to change the sound), crush (0 to 3), four rhythms (few notes to many).
chord: 'line' = the notes of the chord of this bar. A * after it = it stays on the main note when the chords change.
how it moves: chord, arp, bounce, skip, pedal, spread, walk, dice, or a riff: numbers from 0 to 7 = the notes of the chord over two octaves, low to high.
walk5 = it walks on the five lowest of these notes.
pads: the four chords when a person plays them himself: the root, and m = minor, M = major, or D = major with a low 7th, because the high one is not in the scale. Each chord part has its own form of them (FORM)."""
import json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))

SOUND = dict(Bass=0, Pluck=1, Keys=2, Glass=3, Organ=4, Strings=5, Brass=6, Chip=7, Acid=9, Stab=10, Pad=11, Piano=12, Lead=13, Sub=14, Pulse=15)
KIT = dict(Deep=0, Punch=1, Eighty=2, Metal=3)
CHORD = {'1': 0, '5': 1, 'sus2': 2, 'sus4': 3, 'maj': 4, 'min': 5, 'maj7': 6, 'm7': 7, '7': 8, 'maj9': 9, 'm9': 10, 'dim': 11,     # as in the normal mode
         'wide m7': 12, 'wide add9': 13, 'm add9': 14, 'fourths': 15, 'm7 open': 16, 'b9': 17, 'tritone': 18, 'm maj7': 19,       # only here: wider and darker
         'riff a': 20, 'riff b': 21, 'riff c': 22, 'riff d': 23, 'half': 24, 'open9': 25, 'line': 99}
NOTES = {12: (0, 7, 15, 22), 13: (0, 7, 14, 16), 14: (0, 3, 7, 14), 15: (0, 5, 10, 15), 16: (0, 7, 10, 15), 17: (0, 1, 7, 12), 18: (0, 6, 12, 18), 19: (0, 3, 7, 11),
         20: (0, 3, 5, 7), 21: (0, 1, 3, 7), 22: (0, 3, 5, 6), 23: (0, 3, 5, 10), 24: (0, 1, 7, 8), 25: (0, 7, 10, 14)}
CLOSE = {'wide m7': 'm7', 'wide add9': 'maj', 'm add9': 'm9', 'fourths': 'm7', 'm7 open': 'm7', 'b9': 'min', 'tritone': 'riff c', '5': '5', 'open9': 'm7'}   # what a bass or a melody plays over this chord
FORM = {'wide m7': ('wide m7', 'wide add9', 'wide add9'), 'wide add9': ('wide m7', 'wide add9', 'wide add9'), 'min': ('min', 'maj', 'maj'), 'm7': ('m7', 'maj7', '7'), 'm9': ('m9', 'maj9', '7'), 'm add9': ('m add9', 'maj7', 'sus4'), '5': ('5', '5', '5'),
        'fourths': ('fourths', 'sus2', 'sus2'), 'tritone': ('tritone', '5', '5'), 'sus2': ('sus2', 'sus2', 'sus2')}
MOVE = dict(chord=(0, 0), arp=(1, 0), bounce=(1, 1), skip=(1, 2), pedal=(1, 3), spread=(1, 4), dice=(2, 0), walk=(2, 2))

Q = 'x...x...x...x...'; E = 'x.x.x.x.x.x.x.x.'; S = 'x' * 16; O = '..x...x...x...x.'; B = '....x.......x...'; ONE = 'x...............'; TWO = 'x.......x.......'; G = 'x.xxx.xxx.xxx.xx'

STYLES = [
    dict(name='Night', about='Dark synth-pop', tonic=12, bpm=112, swing=0, echo=380, space=430, pump=20, up=36, notes=(0, 3, 5, 7), pads=[(0, 'm'), (-4, 'M'), (5, 'm'), (-2, 'D')],
         drums=[
             ('Four', 'Eighty', 0, 0, 44, [('K', 0, Q), ('S', 1, B), ('H', 2, O), ('C', 3, B), ('H', 3, E), ('h', 4, '.x.x.x.x.x.x.x.x'), ('K', 4, '..............x.')], ('x...', '..xx'), None),
             ('Steel', 'Metal', 6, 0, 46, [('K', 0, 'x.....x...x.....'), ('S', 1, B), ('H', 2, E), ('C', 3, '...x..x......x..'), ('h', 4, '.x.x.x.x.x.x.x.x'), ('K', 4, '...........x....')], ('....', 'x.xx'), None),
             ('Arena', 'Eighty', 6, 0, 56, [('K', 0, 'x......x..x.....'), ('S', 1, B), ('H', 2, Q), ('C', 3, '............x...'), ('H', 3, E), ('K', 4, '..x.............')], ('x...', 'x.xx'), None),
             ('Motor', 'Punch', 0, 0, 42, [('K', 0, Q), ('S', 1, B), ('H', 2, E), ('h', 3, '.x.x.x.x.x.x.x.x'), ('C', 4, '..........x..x..'), ('s', 4, '.......x.x......')], ('x...', '.xxx'), None),
             ('Electro', 'Eighty', 4, 1, 40, [('K', 0, 'x..x......x.....'), ('S', 1, B), ('H', 2, 'xx.xxx.xxx.xxx.x'), ('C', 3, '....x.......x..x'), ('K', 4, '......x.......x.')], ('x..x', 'x.x.'), None),
             ('Pulse', 'Deep', 4, 0, 50, [('K', 0, Q), ('H', 1, O), ('C', 2, '............x...'), ('s', 3, '.......x..x.....'), ('h', 4, S)], None, None)],
         bass=[
             ('Drive', 'Bass', '1', 'chord', 0, 38, 66, 2, 0, 0, [TWO, Q, E, G]),
             ('Octave', 'Pulse', '1', 'arp', 0, 34, 62, 1, 0, 0, [Q, E, G, S]),
             ('Riff', 'Bass', 'riff a*', '00103020', 0, 40, 68, 2, 0, 0, [TWO, 'x..x..x.........', 'x..x..x...x.x...', E]),
             ('Offset', 'Bass', '1', 'chord', 0, 40, 68, 3, 0, 0, ['x.........x.....', 'x..x......x.....', 'x..x..x...x..x..', 'x.xx.xx.x.xx.xx.']),
             ('Sub', 'Sub', '1', 'chord', 0, 44, 72, 16, 10, 0, [ONE, ONE, 'x.........x.....', 'x.....x...x.....']),
             ('Gallop', 'Bass', '1', 'chord', 0, 40, 66, 1, 8, 0, [TWO, 'x..xx..xx..xx..x', G, S])],
         chords=[
             ('Veil', 'Pad', 'line', 'chord', 0, 39, 72, 16, 0, 0, [ONE, ONE, TWO, Q], [(0, 'wide m7'), (-4, 'wide add9'), (5, 'wide m7'), (-5, 'wide m7')]),
             ('Anthem', 'Strings', 'line', 'chord', 1, 39, 68, 16, 0, 0, [ONE, ONE, TWO, Q], [(0, 'min'), (3, 'maj'), (-2, 'maj'), (5, 'min')]),
             ('Chapel', 'Organ', 'line', 'chord', 1, 31, 62, 16, 4, 0, [ONE, TWO, 'x..x..x...x.....', E], [(0, 'min'), (-4, 'maj'), (5, 'min'), (-5, '7')]),
             ('Stabs', 'Brass', 'line', 'chord', 1, 37, 68, 2, 0, 0, [ONE, 'x..x............', 'x..x..x...x.....', 'x..x..x...x..x..'], [(0, 'min'), (0, 'min'), (-4, 'maj'), (-2, 'maj')]),
             ('Frost', 'Keys', 'line', 'chord', 1, 37, 64, 8, 0, 0, [ONE, 'x.....x.........', 'x..x..x...x.....', E], [(0, 'm add9'), (-4, 'maj7'), (0, 'm add9'), (-2, 'sus4')]),
             ('Gate', 'Pad', 'line', 'chord', 0, 45, 76, 1, 6, 0, [Q, E, 'x.xxx.xxx.xxx.x.', S], [(0, '5'), (-4, '5'), (3, '5'), (-2, '5')])],
         melody=[
             ('Arp', 'Pluck', 'line', 'arp', 0, 39, 72, 1, 0, 0, [Q, E, G, S]),
             ('Hook', 'Pulse', 'riff a*', '31203124', 0, 43, 74, 4, 0, 0, [TWO, 'x.....x...x.....', 'x..x..x...x.x...', 'x.xxx.x.x.xxx.x.']),
             ('Chime', 'Glass', 'line', 'walk5', 1, 41, 64, 16, 0, 0, [ONE, 'x.........x.....', 'x.....x...x.....', 'x..x..x...x..x..']),
             ('Lead', 'Lead', 'riff a*', '43454312', 0, 39, 70, 8, 0, 0, [ONE, TWO, 'x.....x.....x...', 'x..x..x..x..x.x.']),
             ('Glitch', 'Chip', 'line', 'dice', 1, 35, 62, 1, 0, 2, ['..x.......x.....', '..x..x....x..x..', '.xx.x.x..xx.x.x.', S]),
             ('Air', 'Strings', 'line', 'walk4', 1, 39, 68, 16, 0, 0, [ONE, ONE, TWO, Q])]),
    dict(name='Rust', about='Industrial', tonic=9, bpm=104, swing=0, echo=240, space=280, pump=30, up=24, notes=(0, 3, 5, 6), pads=[(0, 'm'), (1, 'M'), (-4, 'M'), (-2, 'D')],
         drums=[
             ('Press', 'Punch', 26, 1, 46, [('K', 0, 'x..x....x.x.....'), ('S', 1, B), ('H', 2, E), ('C', 3, B), ('h', 3, '.x.x.x.x.x.x.x.x'), ('K', 4, '.............xx.')], ('x...', 'xxxx'), None),
             ('March', 'Punch', 22, 0, 44, [('K', 0, Q), ('S', 1, '....x.xx....x.xx'), ('H', 2, O), ('C', 3, B), ('s', 4, '..x......x......')], ('x.x.', 'x.xx'), None),
             ('Anvil', 'Metal', 30, 0, 50, [('K', 0, 'x.......x.x.....'), ('S', 1, B), ('C', 2, '...x...x...x...x'), ('H', 3, S), ('K', 4, '...x............')], ('xx..', '..xx'), None),
             ('Engine', 'Punch', 20, 2, 38, [('K', 0, 'x.x...x.x.x...x.'), ('S', 1, B), ('H', 2, '.x.x.x.x.x.x.x.x'), ('C', 3, '............x...'), ('K', 4, '...x............')], ('x.x.', 'x.x.'), None),
             ('Riot', 'Punch', 18, 1, 42, [('K', 0, 'x.x.......xx....'), ('S', 1, B), ('s', 2, '.......x.x.....x'), ('H', 2, E), ('C', 3, B), ('K', 4, '.....x..........')], ('x..x', '.xx.'), None),
             ('Stutter', 'Metal', 24, 2, 42, [('K', 0, 'xxx.....x.......'), ('S', 1, B), ('C', 2, '......xxx.......'), ('H', 3, E), ('K', 4, '..........x..x..')], ('xxxx', '....'), '......x.......x.')],
         bass=[
             ('Grind', 'Bass', 'riff b*', '00010021', 0, 62, 94, 2, 36, 0, [TWO, Q, E, 'x.xxx.x.x.xxx.x.']),
             ('Chug', 'Bass', '5', 'chord', 0, 40, 66, 1, 44, 0, [TWO, 'xx......xx......', 'xx..xx..xx..xx..', 'xx.xxx.xxx.xxx.x']),
             ('Drone', 'Lead', '1', 'chord', 0, 20, 62, 16, 24, 0, [ONE, ONE, ONE, TWO]),
             ('Worm', 'Acid', 'm7*', '04030502', 0, 22, 68, 1, 14, 0, [TWO, 'x..x..x...x.....', 'x.xx.xx.x.xx.xx.', S]),
             ('Piston', 'Pulse', '1', 'chord', 0, 34, 68, 1, 20, 0, [Q, E, G, S]),
             ('Low', 'Bass', '1', 'chord', 0, 56, 86, 3, 28, 1, ['x.....x.........', 'x.....x...x.....', 'x..x..x...x.....', 'x..x..x.x.x..x..'])],
         chords=[
             ('Smog', 'Pad', 'line', 'chord', 1, 23, 56, 16, 6, 0, [ONE, ONE, TWO, Q], [(0, 'm add9'), (0, 'm add9'), (1, 'maj7'), (0, 'm add9')]),
             ('Broken', 'Piano', 'line', 'chord', 1, 35, 62, 16, 6, 1, [ONE, 'x.....x.........', 'x...x.x.........', E], [(0, 'min'), (-4, 'maj7'), (0, 'min'), (1, 'maj7')]),
             ('Wall', 'Brass', 'line', 'chord', 0, 41, 70, 16, 44, 0, [ONE, TWO, 'x..x..x...x.....', E], [(0, '5'), (3, '5'), (5, '5'), (1, '5')]),
             ('Alarm', 'Lead', 'line', 'chord', 1, 35, 66, 1, 20, 1, [ONE, TWO, 'x.x.......x.....', E], [(0, 'tritone'), (0, 'tritone'), (0, 'tritone'), (1, '5')]),
             ('Ash', 'Strings', 'line', 'chord', 1, 33, 62, 16, 0, 0, [ONE, ONE, TWO, Q], [(0, 'sus2'), (-2, 'sus2'), (-4, 'maj7'), (-5, 'm7')]),
             ('Buzz', 'Organ', 'line', 'chord', 0, 33, 68, 1, 28, 0, [Q, E, 'x.xxx.xxx.xxx.x.', S], [(0, '5'), (0, '5'), (1, '5'), (-2, '5')])],
         melody=[
             ('Wire', 'Pluck', 'riff c*', '43424140', 0, 37, 70, 1, 12, 0, [Q, E, G, S]),
             ('Ruin', 'Piano', 'riff c*', '43210121', 1, 37, 64, 16, 5, 1, [ONE, TWO, Q, E]),
             ('Scream', 'Lead', 'riff a*', '45434210', 0, 41, 70, 12, 44, 0, [ONE, TWO, 'x.....x.....x...', 'x..x..x..x..x...']),
             ('Static', 'Chip', 'line', 'dice', 1, 35, 66, 1, 8, 3, ['...x......x.....', '..xx...x..xx...x', '.xxx.xxx.xxx.xxx', S]),
             ('Scrap', 'Glass', 'line', 'dice', 1, 37, 64, 2, 26, 1, ['......x.........', '...x......x.....', '..x..x....x..x..', 'x.x.xx.xx.x.xx.x']),
             ('Siren', 'Strings', 'half*', '01010101', 1, 35, 64, 8, 10, 0, [TWO, Q, E, S])]),
    dict(name='Club', about='Techno', tonic=7, bpm=128, swing=120, echo=430, space=360, pump=65, up=36, notes=(0, 3, 7, 10), pads=[(0, 'm'), (-4, 'M'), (5, 'm'), (-2, 'D')],
         drums=[
             ('Peak', 'Punch', 9, 0, 42, [('K', 0, Q), ('H', 1, O), ('C', 2, B), ('h', 3, 'xx.xxx.xxx.xxx.x'), ('s', 4, '.......x..x.....')], ('....', '..xx'), None),
             ('Roller', 'Deep', 7, 0, 46, [('K', 0, Q), ('h', 1, '.xxx.xxx.xxx.xxx'), ('H', 2, O), ('C', 3, B), ('s', 4, '...x......x.....')], ('x...', '...x'), None),
             ('Minimal', 'Deep', 4, 0, 40, [('K', 0, Q), ('s', 1, '...x......x.....'), ('H', 2, O), ('C', 3, '............x...'), ('C', 4, '.......x........')], None, None),
             ('Hard', 'Punch', 24, 1, 44, [('K', 0, Q), ('C', 1, B), ('H', 2, O), ('H', 3, S), ('K', 4, '...........x..x.')], ('x.xx', '....'), None),
             ('Broken', 'Punch', 9, 0, 44, [('K', 0, 'x.....x...x.....'), ('S', 1, B), ('H', 2, O), ('C', 3, '....x.......x..x'), ('h', 4, S)], ('x..x', '..x.'), None),
             ('Garage', 'Punch', 5, 0, 38, [('K', 0, 'x.........x.....'), ('S', 1, B), ('H', 2, '..x..xx...x..xx.'), ('C', 3, B), ('s', 4, '.......x.x.....x')], ('..x.', 'x..x'), None)],
         bass=[
             ('Roll', 'Bass', '1', 'chord', 1, 30, 56, 1, 10, 0, [O, '..xx..xx..xx..xx', '.xxx.xxx.xxx.xxx', S]),
             ('Acid', 'Acid', 'm7*', '04035014', 1, 16, 76, 1, 10, 0, ['x..x..x.........', 'x..x..x...x.x...', 'x.xx.xx.x.xx.xx.', S]),
             ('Offbeat', 'Bass', '1', 'chord', 0, 42, 70, 2, 4, 0, ['..x.......x.....', O, '..x...x...x..xx.', '..xx..xx..xx..xx']),
             ('Rumble', 'Sub', '1', 'chord', 0, 36, 62, 1, 18, 0, [O, '.xxx.xxx.xxx.xxx', '.xxx.xxx.xxx.xxx', S]),
             ('Jack', 'Pulse', '5', '00201021', 1, 34, 62, 1, 5, 0, ['x..x..x.........', 'x..x..x...x.x...', 'x.xx..x.x.xx.x..', G]),
             ('Deep', 'Sub', '1', 'chord', 0, 44, 70, 4, 10, 0, [ONE, 'x.........x.....', 'x..x......x.....', 'x..x..x...x..x..'])],
         chords=[
             ('Dub', 'Stab', 'line', 'chord', 1, 31, 66, 1, 0, 0, ['...x............', '...x......x.....', '...x..x...x.....', '..x..x..x..x..x.'], [(0, 'fourths'), (0, 'fourths'), (5, 'fourths'), (0, 'fourths')]),
             ('Stab', 'Stab', 'line', 'chord', 1, 39, 74, 1, 6, 0, ['..x.......x.....', O, '..x..xx...x..xx.', '.xx..xx..xx..xx.'], [(0, 'm9'), (0, 'm9'), (5, 'm9'), (5, 'm9')]),
             ('Haze', 'Pad', 'line', 'chord', 1, 31, 66, 16, 0, 0, [ONE, ONE, TWO, Q], [(-4, 'wide add9'), (-4, 'wide add9'), (0, 'wide m7'), (0, 'wide m7')]),
             ('Rave', 'Stab', 'line', 'chord', 1, 53, 84, 2, 14, 0, ['x..x............', 'x..x..x.........', 'x..x..x...x.x...', 'x..x..x..x..x.x.'], [(0, 'min'), (0, 'min'), (-4, 'maj'), (-2, 'maj')]),
             ('Organ', 'Organ', 'line', 'chord', 1, 31, 62, 1, 5, 0, ['..x.......x.....', O, '..x...xx..x...xx', '..xx..xx..xx..xx'], [(0, 'm7'), (0, 'm7'), (5, 'm7'), (5, 'm7')]),
             ('Drone', 'Strings', 'line', 'chord', 0, 25, 60, 16, 8, 0, [ONE, ONE, ONE, TWO], [(0, '5'), (0, '5'), (0, '5'), (0, '5')])],
         melody=[
             ('Loop', 'Pluck', 'm7*', '453463', 0, 33, 72, 1, 0, 0, [TWO, 'x..x..x.........', 'x..x..x..x..x.x.', S]),
             ('Blip', 'Chip', 'm7*', 'walk6', 1, 31, 60, 1, 0, 0, ['......x.........', '......x...x.....', '..x...x...x..x..', '..x.x.x...x.xxx.']),
             ('Bell', 'Glass', 'm9*', '35465324', 1, 37, 62, 8, 0, 0, [ONE, 'x..x............', 'x..x..x...x.....', E]),
             ('Zap', 'Acid', 'm7*', '05341642', 1, 39, 96, 1, 12, 0, ['x..x..x.........', 'x.xx..x.x.xx..x.', 'xx.xxx.xxx.xxx.x', S]),
             ('Air', 'Pad', 'line', 'walk4', 1, 31, 62, 16, 0, 0, [ONE, ONE, TWO, Q]),
             ('Ping', 'Glass', '1*', 'chord', 1, 33, 60, 1, 0, 0, ['...x............', '...x......x.....', '...x..x....x..x.', '.x.x.xx..x.x.xx.'])]),
    dict(name='Smoke', about='Trip-hop', tonic=10, bpm=80, swing=560, echo=300, space=480, pump=18, up=36, notes=(0, 3, 5, 10), pads=[(0, 'm'), (5, 'm'), (-4, 'M'), (-5, 'm')],
         drums=[
             ('Dust', 'Punch', 8, 1, 40, [('K', 0, 'x......x..x.....'), ('S', 1, B), ('H', 2, E), ('s', 3, '.........x.....x'), ('h', 4, '.......x.......x'), ('K', 4, '..x.............')], ('x...', 'x..x'), None),
             ('Slow', 'Deep', 10, 1, 52, [('K', 0, 'x..x......x.....'), ('S', 1, '........x.......'), ('H', 2, Q), ('H', 3, E), ('s', 4, '.......x......x.')], ('x...', '..x.'), None),
             ('Break', 'Punch', 8, 1, 38, [('K', 0, 'x.x.......xx....'), ('S', 1, B), ('s', 2, '.......x.x......'), ('H', 2, E), ('h', 4, '.x.x.x.x.x.x.x.x')], ('x..x', '.x..'), None),
             ('Boom', 'Deep', 6, 0, 62, [('K', 0, 'x.....x...x.....'), ('C', 1, B), ('H', 2, E), ('h', 3, '.x.x.x.x.x.x.x.x'), ('K', 4, '...x............')], ('x...', '..x.'), '......x......x..'),
             ('Brush', 'Punch', 0, 1, 34, [('K', 0, 'x.........x.....'), ('H', 1, 'x...x..xx...x..x'), ('s', 2, B), ('C', 4, '............x...'), ('s', 3, '...x.....x......')], None, None),
             ('Drop', 'Punch', 6, 0, 42, [('K', 0, '........x.......'), ('S', 1, '........x.......'), ('H', 2, E), ('C', 3, '...x......x.....'), ('h', 4, '.x.x.x.x.x.x.x.x')], ('x...', '...x'), None)],
         bass=[
             ('Sub', 'Sub', '1', 'chord', 0, 42, 70, 6, 10, 0, [ONE, 'x.........x.....', 'x......x..x.....', 'x..x..x...x..x..']),
             ('Walk', 'Bass', 'line', 'walk4', 0, 26, 50, 4, 0, 0, [TWO, Q, 'x...x..xx...x..x', 'x.xxx.x.x.xxx.x.']),
             ('Dub', 'Sub', 'line', '00320103', 0, 38, 64, 3, 12, 0, ['x.....x.........', 'x.....x...x.....', 'x..x..x...x.....', 'x..x..x...x.xx..']),
             ('Fuzz', 'Bass', '1', 'chord', 0, 52, 80, 4, 30, 1, ['x.........x.....', 'x..x......x.....', 'x..x..x...x.....', 'x..xx.x...x..xx.']),
             ('Pick', 'Pluck', '5', 'bounce', 0, 20, 46, 2, 0, 0, [TWO, 'x..x..x...x.....', E, G]),
             ('Drone', 'Lead', '1', 'chord', 0, 14, 48, 16, 8, 0, [ONE, ONE, ONE, TWO])],
         chords=[
             ('Keys', 'Keys', 'line', 'chord', 1, 33, 60, 10, 0, 0, [ONE, 'x.........x.....', 'x......x..x.....', 'x..x..x...x.....'], [(0, 'm9'), (5, 'm9'), (-4, 'maj9'), (-5, 'm7')]),
             ('Noir', 'Strings', 'line', 'chord', 1, 29, 58, 16, 0, 0, [ONE, ONE, TWO, Q], [(0, 'min'), (-4, 'maj7'), (5, 'm9'), (-5, '7')]),
             ('Vamp', 'Organ', 'line', 'chord', 1, 25, 56, 3, 6, 0, [ONE, 'x......x........', 'x......x..x.....', 'x..x...x..x..x..'], [(0, 'm7'), (5, '7'), (0, 'm7'), (5, '7')]),
             ('Velvet', 'Pad', 'line', 'chord', 1, 27, 58, 16, 0, 0, [ONE, ONE, TWO, Q], [(-4, 'wide add9'), (0, 'wide m7'), (-4, 'wide add9'), (-2, 'sus4')]),
             ('Horns', 'Brass', 'line', 'chord', 1, 25, 56, 4, 0, 1, [ONE, 'x.....x.........', 'x.....x...x.....', 'x..x..x...x.....'], [(0, 'm9'), (0, 'm9'), (5, 'm9'), (-2, '7')]),
             ('Glow', 'Glass', 'line', 'chord', 1, 31, 56, 16, 0, 0, [ONE, 'x.........x.....', 'x.....x...x.....', E], [(0, 'm9'), (3, 'maj7'), (-4, 'maj9'), (-2, 'sus4')])],
         melody=[
             ('Vibes', 'Glass', 'line', 'walk5', 1, 31, 56, 8, 0, 0, ['......x.........', '......x...x.....', '...x..x...x.....', 'x..x..x...x..x..']),
             ('Piano', 'Piano', 'riff d*', '43210123', 1, 33, 60, 8, 0, 1, [ONE, 'x.....x.........', 'x..x..x...x.....', 'x..x.xx...x.xx..']),
             ('Horn', 'Brass', 'riff a*', '43231201', 0, 29, 58, 6, 0, 0, [ONE, 'x.........x.....', 'x.....x...x.....', 'x..x..x...x..x..']),
             ('Harp', 'Pluck', 'line', 'spread', 1, 27, 58, 2, 0, 0, ['x.x.x.x.........', E, G, S]),
             ('Air', 'Strings', 'line', 'walk4', 1, 31, 60, 16, 0, 0, [ONE, ONE, TWO, Q]),
             ('Radio', 'Lead', 'riff d*', '45434210', 0, 29, 58, 8, 10, 2, [ONE, TWO, 'x.....x...x.....', 'x..x..x...x.x...'])])]
PLAYERS = ('bass', 'chords', 'melody')
NI = 6
# What the display says: "The band plays" + the music, two short sentences about it, and for each part "The bass plays" + these words. At most 21 characters, and then a period.
SAY = {
    'Night': ('dark synth-pop', ('You hear cold, wide chords.', 'The bass drives through an empty city.'),
              dict(drums=('a straight beat', 'a cold steel beat', 'a big arena beat', 'a fast motor beat', 'an electro beat', 'a soft pulse'),
                   bass=('driving eighth notes', 'a line in octaves', 'a short riff', 'notes off the beat', 'long, very low notes', 'a gallop'),
                   chords=('a soft, wide pad', 'big string chords', 'church organ chords', 'short brass hits', 'cold, clear chords', 'a pulsing pad'),
                   melody=('a fast arpeggio', 'a short hook', 'slow glass chimes', 'a long lead line', 'random chip notes', 'high, slow strings'))),
    'Rust': ('industrial music', ('You hear distorted drums.', 'The bass runs like a machine.'),
             dict(drums=('a machine press', 'a hard march', 'hits on an anvil', 'a running engine', 'a wild, broken beat', 'a beat that stutters'),
                  bass=('a grinding riff', 'fast, heavy chugs', 'one long drone', 'a crawling acid line', 'hits like a piston', 'low, broken notes'),
                  chords=('a thick, dark cloud', 'a broken piano', 'a wall of distortion', 'an alarm', 'cold, thin strings', 'an electric buzz'),
                  melody=('a nervous, fast line', 'a lonely piano', 'a screaming lead', 'digital static', 'scraps of metal', 'a slow siren'))),
    'Club': ('techno', ('You hear a hard kick in a dark room.', 'The chords echo off the walls.'),
             dict(drums=('a big techno beat', 'a rolling beat', 'a minimal beat', 'a hard techno beat', 'a broken beat', 'a garage beat'),
                  bass=('a rolling line', 'an acid line', 'between the kicks', 'a low rumble', 'a bouncing line', 'deep, round notes'),
                  chords=('one echoing chord', 'short, warm stabs', 'a slow, warm haze', 'rave stabs', 'organ off the beat', 'one endless chord'),
                  melody=('a hypnotic loop', 'a few small blips', 'a distant bell', 'a wild acid line', 'a high, soft pad', 'one note that echoes'))),
    'Smoke': ('trip-hop', ('You hear dusty drums and a soft piano.', 'The bass is very deep.'),
              dict(drums=('a dusty beat', 'a slow, heavy beat', 'an old drum break', 'a deep, booming kick', 'soft brushes', 'a one-drop beat'),
                   bass=('slow, very low notes', 'a walking line', 'a deep dub line', 'a dirty, fuzzy line', 'soft plucked notes', 'one long, dark note'),
                   chords=('warm electric piano', 'film noir strings', 'a smoky organ', 'a soft velvet pad', 'old, dusty horns', 'chords that glow'),
                   melody=('a vibraphone', 'a late-night piano', 'a lonely horn', 'a quiet harp', 'high, distant strings', 'an old radio tune')))}

def mask(s):
    s = s.replace(' ', ''); assert len(s) == 16 and set(s) <= set('x.'), s
    return sum(1 << i for i, c in enumerate(s) if c == 'x')

def levels():
    f = os.path.join(HERE, 'levels.json')
    return json.load(open(f)) if os.path.exists(f) else {}

def header():
    L = levels(); o = ['/* The four styles of the easy mode. Made by styles.py: do not edit it here. */', f'#define NST {len(STYLES)}                                /* styles */', f'#define NI  {NI}                                /* parts for each player in each style; after them comes what the person has tapped */',
                       'typedef struct { uint8_t kit, vol, dirt, crush, tone; uint16_t fill, roll; uint32_t hit[8]; } Beat;   /* fill: the last four steps of each fourth bar, 1 = there is one, then kick and snare; roll: two hats on this step. hit: 16 steps, drum << 16, soft << 18, zone << 20, used << 24 */',
                       'typedef struct { uint8_t snd, type, mode, shape, stay, lo, hi, vol, len, dirt, crush, rlen; int8_t up; uint16_t r[4]; uint32_t riff; } Player;   /* stay: it does not follow the chords; tone from, to, in 10 of 1000; the longest note in steps; the rhythms, few notes to many; the order of a riff, 3 bits for each note */',
                       'typedef struct { uint8_t tonic, bpm, pump, up; int16_t swing, echo, space; uint8_t note[4]; int8_t root[NI][4]; uint8_t chord[NI][4], line[NI][4]; int8_t proot[4]; uint8_t pchord[NI][4], pline[NI][4]; } Style;   /* pump: how much a kick turns the others down, in 100; for each part of the chord player: four bars; the same for the four chords that a person plays */']
    D = 'KSHC'; a = []
    for st in STYLES:
        rows = []
        for name, kit, dirt, crush, tone, hits, fill, roll in st['drums']:
            v = L.get(f"{st['name']}/drums/{name}", 84); h = [mask(p) | D.index(d.upper()) << 16 | (d.islower()) << 18 | z << 20 | 1 << 24 for d, z, p in hits]; assert len(h) <= 8, name
            f = 0 if fill is None else 1 | sum((fill[0][i] == 'x') << (1 + i) | (fill[1][i] == 'x') << (5 + i) for i in range(4))
            rows.append(f"    /* {name:8s} */ {{ {KIT[kit]}, {v}, {dirt}, {crush}, {tone}, {f:#x}, {mask(roll) if roll else 0:#06x}, {{ {', '.join(f'{x:#x}' for x in h)} }} }}")
        assert len(rows) == NI; a.append('  { ' + f"/* {st['name']} */\n" + ',\n'.join(rows) + ' }')
    o.append('static const Beat EDR[NST][NI] = {\n' + ',\n'.join(a) + ' };'); a = []
    for st in STYLES:
        b = []
        for pl in PLAYERS:
            rows = []
            for q in st[pl]:
                name, snd, ch, move, up, lo, hi, ln, dirt, crush, r = q[:11]; stay = ch.endswith('*'); ch = ch.rstrip('*')
                top = re.fullmatch(r'(walk|dice)(\d)', move); move = top[1] if top else move
                mode, shape = MOVE.get(move, (2, 1)); riff = move if move not in MOVE else ''; assert riff == '' or (set(riff) <= set('01234567') and len(riff) <= 8), name
                v = L.get(f"{st['name']}/{pl}/{name}", 70)
                rows.append(f"      /* {name:8s} */ {{ {SOUND[snd]}, {CHORD[ch]}, {mode}, {shape}, {int(stay)}, {lo}, {hi}, {v}, {ln}, {dirt}, {crush}, {int(top[2]) if top else len(riff)}, {up}, {{ {', '.join(f'{mask(x):#06x}' for x in r)} }}, {sum(int(c) << 3 * i for i, c in enumerate(riff)):#x} }}")
            assert len(rows) == NI; b.append('    { ' + f'/* {pl} */\n' + ',\n'.join(rows) + ' }')
        a.append('  { ' + f"/* {st['name']} */\n" + ',\n'.join(b) + ' }')
    o.append('static const Player EPL[NST][3][NI] = {\n' + ',\n'.join(a) + ' };'); a = []
    for st in STYLES:
        pr = [q[11] for q in st['chords']]; p = lambda f: '{ ' + ', '.join('{ ' + ', '.join(str(f(FORM[x[0][1]]['mMD'.index(k)])) for _, k in st['pads']) + ' }' for x in pr) + ' }'
        m = lambda f: '{ ' + ', '.join('{ ' + ', '.join(str(f(x)) for x in p) + ' }' for p in pr) + ' }'
        a.append(f"  /* {st['name']:6s} */ {{ {st['tonic']}, {st['bpm']}, {st['pump']}, {st['up']}, {st['swing']}, {st['echo']}, {st['space']}, {{ {', '.join(map(str, st['notes']))} }},\n    {m(lambda x: x[0])},\n    {m(lambda x: CHORD[x[1]])},\n    {m(lambda x: CHORD[CLOSE.get(x[1], x[1])])},\n    {{ {', '.join(str(x[0]) for x in st['pads'])} }},\n    {p(lambda x: CHORD[x])},\n    {p(lambda x: CHORD[CLOSE.get(x, x)])} }}")
    o.append('static const Style STYLE[NST] = {\n' + ',\n'.join(a) + ' };')
    return '\n'.join(o) + '\n'

def names():
    note = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']; q = lambda l: '[' + ', '.join(f"'{x}'" for x in l) + ']'; o = []
    for s in STYLES:
        music, about, say = SAY[s['name']]; parts = [say[pl] for pl in ('drums', *PLAYERS)]; assert all(len(p) == NI and max(map(len, p)) <= 21 for p in parts), s['name']
        o.append(f"  {{ music: '{music}', about: {q(about)}, notes: {q(note[(s['tonic'] + n) % 12] for n in s['notes'])}, chords: {q(note[(s['tonic'] + r) % 12] + 'm' * (k == 'm') for r, k in s['pads'])},\n    parts: [{', '.join(q(p) for p in parts)}] }}")
    return 'const STYLES = [\n' + ',\n'.join(o) + '\n];'

if __name__ == '__main__':
    open(os.path.join(HERE, 'styles.h'), 'w').write(header()); f = os.path.join(HERE, '..', 'web', 'index.html'); s = open(f).read(); a = '/* styles, made by core/styles.py */\n'
    if a in s: i = s.index(a) + len(a); j = s.index('\n];', i) + 3; s = s[:i] + names() + s[j:]; open(f, 'w').write(s)
    print('styles.h', len(open(os.path.join(HERE, 'styles.h')).read()), 'bytes;', 'names in the page' if a in s else 'the page has no place for the names yet')
