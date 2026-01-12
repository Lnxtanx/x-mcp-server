import tweepy
import datetime

# Credentials (hardcoded for verification matching main.py)
API_KEY = "GcDS7fo5yznt9BNqpwwJ0UDgE"
API_SECRET = "7ooaDUT3IbalqEx5eF7jm4sIT6wvaYF6snnwi7a97TYyYZydsR"
ACCESS_TOKEN = "1535274088649969664-V834NOgAOklmF1ytvpZxnwASwd1zCj"
ACCESS_TOKEN_SECRET = "0spd9ZevgX8nzEu1WvI1luEUmReUmqt1fpLa1tFENr5Y0"
BEARER_TOKEN = "AAAAAAAAAAAAAAAAAAAAAEu66wEAAAAA1JbjmtPXJUkUPIYVdtYuuwI9ypQ%3Dek6hXRUL84SImRHo4HP8ie4s9bwlPsbSoGfwaNkJF0T8jpf7il"

def verify_credentials_and_post():
    print("Initializing Twitter Client...")
    
    # Initialize Client (v2) - OAuth 1.0a only for Free Tier
    client = tweepy.Client(
        consumer_key=API_KEY,
        consumer_secret=API_SECRET,
        access_token=ACCESS_TOKEN,
        access_token_secret=ACCESS_TOKEN_SECRET
    )

    try:
        # 1. Verify credentials by getting me
        print("Verifying credentials...")
        me = client.get_me()
        if me.data:
            print(f"✅ Authenticated as: {me.data.name} (@{me.data.username})")
            print(f"User ID: {me.data.id}")
        else:
            print("❌ Initial verification failed: No user data returned.")
            return

        # 2. Post a test tweet (v2)
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        tweet_text = f"Test automated tweet from MCP Server (v2) at {timestamp} 🤖"
        
        print(f"\nAttempting to post tweet: '{tweet_text}'")
        response = client.create_tweet(text=tweet_text)
        
        if response.data:
            tweet_id = response.data['id']
            print(f"\n✅ Tweet posted successfully!")
            print(f"Tweet ID: {tweet_id}")
            print(f"URL: https://twitter.com/user/status/{tweet_id}")
            
            # Optional: Delete it immediately to clean up?
            # print("To delete this tweet, use the delete_tweet tool with ID:", tweet_id)
        else:
            print("❌ Failed to post tweet (No data in response).")

    except tweepy.TweepyException as e:
        print(f"\n❌ Error occurred: {str(e)}")
        # Print details if available
        if hasattr(e, 'response') and e.response is not None:
             print(f"Response Status: {e.response.status_code}")
             print(f"Response Headers: {e.response.headers}")
             print(f"Response Text: {e.response.text}")

if __name__ == "__main__":
    verify_credentials_and_post()
