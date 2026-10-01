# Metroid Dread

## Where is the options page?

The [player options page for this game](../player-options) contains all the options you need to configure and export a
config file.

## What does randomization do to this game?

Every upgrade and expansion Samus would normally find on ZDR is moved somewhere else in the multiworld. Some of them
may be in another player's game, and some of your pickups hold items for other players. Logic makes sure the game can
always be finished, but you may have to visit areas in a very different order than in the vanilla game.

The logic comes from [Randovania](https://github.com/randovania/randovania)'s Metroid Dread database. By default no
tricks are required; like in Randovania, you can enable each of its 26 tricks at the difficulty you're comfortable with
(for example `trick_wall_jump: intermediate` in your YAML). A handful of pickups can only be reached with tricks: when
your tricks don't reach them, they still count as checks but only ever hold filler.

## What is the goal?

Defeat Raven Beak and escape ZDR on Samus's ship. If **Required Metroid DNA** is above 0, you also need that many
Metroid DNA items before you can reach Raven Beak in Itorash.

## What items and locations get shuffled?

Every item pickup in the game is a location: major upgrades from Chozo statues and bosses, Energy Tanks and Parts,
Missile Tanks, Missile+ Tanks and Power Bomb Tanks.

The shuffled items are every beam, missile type, suit, Morph Ball ability and movement upgrade, plus Pulse Radar,
Phantom Cloak and Screw Attack (each of those three can be made a starting item in the options), the vanilla number of
expansions, and any Metroid DNA the goal requires. Samus always starts with Missiles and Slide.

## Which items can be in another player's world?

Any shuffled item can be placed in another player's world.

## What does another world's item look like in Metroid Dread?

Pickups holding another game's item appear as a generic item sphere; Metroid Dread items, yours or another Dread
player's, show their own model. Collecting another player's item shows a caption such as "Found Joe's Hookshot.".
Your own items keep Dread's usual pickup messages. The Pickup Model Style option can hide models, names and
messages, as in Randovania.

## When the player receives an item, what happens?

An item from another player appears with a message such as "Received Morph Ball from Joe.". Your own items, found in
your own game, are delivered quietly since you already saw their pickup message.

## Are there hints in the game?

Yes. Each Navigation Station names an important item hidden in your game (it may belong to any player) and the area
it is in, such as "Joe's Hookshot can be found in Burenia.". When Metroid DNA is required, the game's objective text
also says where each DNA is, including in other players' worlds (at Dairon's north Navigation Station, which then
has no item hint). With **Enable Random Hints** off, the Navigation Stations only tell jokes, as in Randovania.

## I'm stuck and can't go back (softlocked). What can I do?

Use a Save Station: the patch adds the option to warp back to your starting point from any Save Station.

## Does Metroid Dread support Death Link?

Yes. With **Death Link** on, when Samus dies, every other Death Link player dies too, and the other way round.
