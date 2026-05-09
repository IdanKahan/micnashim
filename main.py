import discord
from discord.ext import commands, tasks
import requests
import datetime
import pytz
from zoneinfo import ZoneInfo
import os
from webserver import keep_alive

# Define constants
bot_token = os.environ.get('bot_token')
api_key = os.environ.get('api_key')
CHANNEL_ID = 1249840156605677628  # Replace with your target channel ID

# Define all intents
intents = discord.Intents().all()

# Initialize bot with intents
bot = commands.Bot(command_prefix='/', intents=intents)

# Set Israel Timezone
israel_tz = pytz.timezone('Asia/Jerusalem')
# Set the exact time to send the message (06:00 AM Israel time)
# zoneinfo must be used here — pytz zones attached to datetime.time use LMT offsets,
# causing discord.py to compute the wrong fire time.
send_time = datetime.time(hour=6, minute=0, tzinfo=ZoneInfo('Asia/Jerusalem'))

# Event listener for bot's on_ready event
@bot.event
async def on_ready():
    await bot.tree.sync()  # Required to sync hybrid/slash commands with Discord
    print(f'{bot.user.name} has connected to Discord!')
    
    # Start tasks only if they aren't already running (prevents reconnect crashes)
    if not daily_shorts.is_running():
        daily_shorts.start()
    if not status_updater.is_running():
        status_updater.start()

async def send_shorts(channel):
    weather_data = get_weather()

    if 'forecast' not in weather_data:
        await channel.send("Error: Unable to fetch weather data.")
        return

    average_temp, forecast_date = get_afternoon_average_temp(weather_data)

    if average_temp is None:
        await channel.send("Error: Could not calculate average temperature.")
        return

    video_path = get_video_path(average_temp)
    formatted_date = datetime.datetime.strptime(forecast_date, "%Y-%m-%d").strftime("%d/%m/%Y")

    if not os.path.exists(video_path):
        await channel.send(f"{formatted_date}\n(Video file `{video_path}` is missing from the server.)")
        return

    await channel.send(content=formatted_date, file=discord.File(video_path))


@bot.hybrid_command(name="shorts", description="Get the shorts forecast for today")
async def shorts(ctx: commands.Context):
    await ctx.defer()
    await send_shorts(ctx.channel)


# Function to fetch weather data from WeatherAPI
def get_weather():
    latitude = 32.15
    longitude = 34.83
    url = f'http://api.weatherapi.com/v1/forecast.json?key={api_key}&q={latitude},{longitude}&days=1'
    response = requests.get(url)
    return response.json()

# Function to get average temperature for the afternoon (12 PM to 6 PM Israel time, 9 AM to 3 PM UTC)
def get_afternoon_average_temp(weather_data):
    afternoon_hours_utc = ['09:00', '10:00', '11:00', '12:00', '13:00', '14:00', '15:00']

    temperatures = []
    for hour in weather_data['forecast']['forecastday'][0]['hour']:
        hour_time = hour['time'].split(' ')[1]
        if hour_time in afternoon_hours_utc:
            temperatures.append(hour['temp_c'])

    if temperatures:
        average_temp = sum(temperatures) / len(temperatures)
        return average_temp, weather_data['forecast']['forecastday'][0]['date']
    return None, None

# Function to get video path based on temperature
def get_video_path(temperature):
    print(f"Calculated average temperature: {temperature}°C")  # Debugging statement
    if temperature >= 30:
        print("Selected video: very_hot.mp4")  # Debugging statement
        return "very_hot.mp4"  # Local path to the "very hot" video
    elif temperature >= 24:
        print("Selected video: hot.mp4")  # Debugging statement
        return "hot.mp4"  # Local path to the "hot" video
    elif temperature < 15:
        print("Selected video: very_cold.mp4")  # Debugging statement
        return "very_cold.mp4"  # Local path to the "very cold" video
    else:
        print("Selected video: cold.mp4")  # Debugging statement
        return "cold.mp4"  # Local path to the "cold" video


# Background Task 1: Update the bot's status with a countdown every minute
@tasks.loop(minutes=1)
async def status_updater():
    now = datetime.datetime.now(israel_tz)
    target_time = now.replace(hour=6, minute=0, second=0, microsecond=0)
    
    # If it's already past 6:00 AM today, target 6:00 AM tomorrow
    if now >= target_time:
        target_time += datetime.timedelta(days=1)
        
    time_left = target_time - now
    
    # Calculate hours and minutes remaining
    hours, remainder = divmod(int(time_left.total_seconds()), 3600)
    minutes, _ = divmod(remainder, 60)
    
    status_message = f"Next update in {hours}h {minutes}m"
    
    # Change the bot's status
    await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.watching, name=status_message))


# Background Task 2: Send the video exactly at 6:00 AM Israel time
@tasks.loop(time=send_time)
async def daily_shorts():
    channel = bot.get_channel(CHANNEL_ID)
    if channel:
        await send_shorts(channel)


# Keep the bot alive with a webserver
keep_alive()

# Run the bot
bot.run(bot_token)