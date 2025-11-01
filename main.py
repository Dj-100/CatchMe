import os
import random
import discord
from discord.ext import commands
from dotenv import load_dotenv
import asyncio

load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.reactions = True

bot = commands.Bot(command_prefix='!', intents=intents)


def load_words():
    words = {}
    try:
        with open('words.txt', 'r') as f:
            current_category = None
            for line in f:
                line = line.strip()
                if line.endswith(':'):
                    current_category = line[:-1]
                    words[current_category] = []
                elif line and current_category:
                    words[current_category].append(line)
    except FileNotFoundError:
        print("words.txt file not found. Using default words.")
        words = {"Default": ["Word1", "Word2", "Word3"]}
    return words


words_by_category = load_words()
games = {}


class Game:

    def __init__(self, players, category, word, impostors):
        self.players = players
        self.category = category
        self.word = word
        self.impostors = impostors
        self.poll_message = None
        self.instruction_message = None
        self.voted = set()
        self.votes = {}


@bot.event
async def on_ready():
    print(f'{bot.user} has connected to Discord!')


@bot.command(name='startgame')
async def start_game(ctx, *players: discord.Member):
    if len(players) < 3:
        await ctx.send("At least 3 players are needed to start the game.")
        return

    game_id = ctx.channel.id
    if game_id in games:
        await ctx.send(
            "A game is already in progress in this channel. Please end it first."
        )
        return

    num_players = len(players)
    if num_players <= 5:
        num_impostors = 1
    elif num_players <= 8:
        num_impostors = 2
    else:
        num_impostors = 3

    category = random.choice(list(words_by_category.keys()))
    word = random.choice(words_by_category[category])
    impostors = random.sample(players, num_impostors)

    game = Game(players, category, word, impostors)
    games[game_id] = game

    for player in players:
        try:
            if player in impostors:
                await player.send(
                    f"You are an Impostor! The category is '{category}'.")
            else:
                await player.send(
                    f"The word for this round is: **{word}** (Category: {category})"
                )
        except discord.Forbidden:
            await ctx.send(
                f"Warning: Could not send DM to {player.name}. Make sure DMs are enabled."
            )

    impostor_count_str = "is 1 Impostor" if num_impostors == 1 else f"are {num_impostors} Impostors"
    await ctx.send(
        f"The game has started with {num_players} players! There {impostor_count_str} among you. Check your DMs for your role."
    )


@bot.command(name='vote')
async def vote(ctx):
    game_id = ctx.channel.id
    if game_id not in games:
        await ctx.send("No active game in this channel.")
        return

    game = games[game_id]
    if ctx.author not in game.players:
        await ctx.send("You're not part of this game.")
        return

    players = game.players
    options = [
        f"{i+1}\N{COMBINING ENCLOSING KEYCAP} {player.name}"
        for i, player in enumerate(players)
    ]
    options_str = "\n".join(options)

    poll_message = await ctx.send(
        f"Who do you think is an impostor?\n\n{options_str}")

    for i in range(len(players)):
        await poll_message.add_reaction(f"{i+1}\N{COMBINING ENCLOSING KEYCAP}")

    game.poll_message = poll_message
    instruction_message = await ctx.send(
        "Vote by reacting to the poll. The game will end once everyone has voted."
    )
    game.instruction_message = instruction_message


@bot.command(name='endgame')
async def manual_end_game(ctx):
    game_id = ctx.channel.id
    if game_id in games:
        del games[game_id]
        await ctx.send("The game has been manually ended.")
    else:
        await ctx.send("No game is currently active.")


@bot.event
async def on_reaction_add(reaction, user):
    if user == bot.user:
        return

    message = reaction.message
    game_id = message.channel.id

    if game_id not in games:
        return

    game = games[game_id]

    if game.poll_message is None or message.id != game.poll_message.id:
        return

    if user not in game.players:
        await reaction.remove(user)
        return

    if user in game.voted:
        await reaction.remove(user)
        return

    try:
        voted_index = int(str(reaction.emoji)[0]) - 1
        if not (0 <= voted_index < len(game.players)):
            await reaction.remove(user)
            return
    except ValueError:
        await reaction.remove(user)
        return

    game.voted.add(user)
    voted_player = game.players[voted_index]
    game.votes[voted_player] = game.votes.get(voted_player, 0) + 1

    if len(game.voted) == len(game.players):
        await end_game_logic(message.channel, game_id)


async def end_game_logic(channel, game_id):
    if game_id not in games:
        return

    game = games[game_id]

    votes = game.votes
    if not votes:
        await channel.send("No votes were cast. Ending the game.")
        del games[game_id]
        return

    max_votes = max(votes.values())
    most_voted = [p for p, v in votes.items() if v == max_votes]
    impostor_names = [imp.name for imp in game.impostors]
    caught_impostors = [p for p in most_voted if p in game.impostors]

    result_message = f"**Voting Results:**\n"
    for player, count in votes.items():
        result_message += f"{player.name}: {count} vote(s)\n"
    result_message += f"\nMost voted: {', '.join([p.name for p in most_voted])}\n"
    result_message += f"The impostor(s) were: **{', '.join(impostor_names)}**\n\n"

    if len(caught_impostors) > 0:
        result_message += "🎉 **An impostor was caught! The Insiders win!** 🎉"
    else:
        result_message += "🕵️ **No impostors were caught! The Impostors win!** 🕵️"

    result_message += f"\nThe word was **'{game.word}'** from the '{game.category}' category."

    await channel.send(result_message)

    try:
        if game.poll_message:
            await game.poll_message.delete()
        if game.instruction_message:
            await game.instruction_message.delete()
    except discord.NotFound:
        pass

    del games[game_id]


bot.run(TOKEN)
