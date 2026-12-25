"""Every text of the public website that the owner can change, with its original words.

The table page_text holds only what somebody has changed. So a new text in this file is on the website at once, and
"back to the original" is always possible. Words in braces are numbers and names from the settings, for example {deposit}.
"""

from dataclasses import dataclass, field
from typing import Any

from app.data.places import PLACES, PlaceFact

LINE, TEXT, LIST, PICTURE = "line", "text", "list", "picture"


@dataclass(frozen=True, slots=True)
class Field:
    name: str
    label: str
    text: str
    # A line, a text with paragraphs, a list with one point per line, or a picture
    kind: str = LINE
    most: int = 120


@dataclass(frozen=True, slots=True)
class PageFact:
    key: str
    name: str
    fields: tuple[Field, ...]
    # Pages of ideas and towns have an address that can be renamed. For them this is empty.
    address: str = ""

    @property
    def by_name(self) -> dict[str, Field]:
        return {one.name: one for one in self.fields}


def head(title: str, description: str) -> tuple[Field, Field]:
    """What search engines and shared links show."""
    return (
        Field("title", "Title in search results", title, most=70),
        Field("description", "Description in search results", description, TEXT, 200),
    )


def step(number: int, title: str, text: str) -> tuple[Field, Field]:
    return Field(f"step{number}_title", f"Step {number}, headline", title), Field(f"step{number}_text", f"Step {number}, text", text, TEXT, 400)


PAGES: list[PageFact] = [
    PageFact("home", "Home", (
        *head(
            "Foldwell, event rentals in San Diego County",
            "Draw your event to scale, see the price and book the date. Tents, tables, chairs, floors and lights, set up in San Diego County.",
        ),
        Field("headline", "Headline, two lines", "Put your party\non paper.", TEXT, 60),
        Field("lead", "Below the headline", "Plan it to scale, see the price, book the date. We bring everything on the plan.", TEXT, 200),
        Field("journey", "One drawing, headline", "One drawing runs the whole company."),
        Field("journey_text", "One drawing, text", "This is the paper model from the top of the page, seen from the air. From here it travels through our company, and nobody ever types it again.", TEXT, 400),
        *step(1, "First it is a price.", "Every piece on the drawing is a line on the list. Move a table and nothing changes. Add one, and you see what it costs with its cloth, its chairs and the tax."),
        *step(2, "Then it is a contract.", "The drawing you sign is the drawing we build. You type your name, pay {deposit}, and from that minute the pieces are yours for the day."),
        *step(3, "Then it is a load list.", "The office puts it on one of {trucks} trucks. The list knows how many stacks of chairs that makes, what they weigh and whether they still fit."),
        *step(4, "Then it stands in your garden.", "The crew has the same drawing on the phone, in feet. It works without a signal too, because the best views have none."),
        *step(5, "And then it all comes home.", "We count what comes back. If something is missing, you see a photo and a price first, and you can answer before we charge anything."),
        Field("ideas", "Event ideas, headline", "Six parties to copy."),
        Field("ideas_text", "Event ideas, text", "Complete plans with a price. Take one, put in your own number of guests and move the tables until it is yours.", TEXT, 300),
        Field("rentals", "Rentals, headline", "{items} things, one warehouse."),
        Field("rentals_text", "Rentals, text", "We own what we rent out. The number on the page is the number on the shelf.", TEXT, 300),
        Field("areas", "Service area, headline", "One price for every town."),
        Field("areas_text", "Service area, text", "Delivery and pickup cost the same for one table and for five tents. The minutes are for our trucks, and they are never in a hurry.", TEXT, 300),
        Field("closing", "Last lines, headline", "Rather talk to somebody?"),
        Field("closing_text", "Last lines, text", "Call the office. Everybody there has carried a tent pole at least once.", TEXT, 300),
    ), "/"),
    PageFact("rentals", "Rentals", (
        *head("Tents, tables, chairs and lights to rent | Foldwell", "{items} rental items with real sizes, prices and the number we own. Tents from 20 by 20 ft, tables, chairs, floors, lights and heaters in San Diego County."),
        Field("headline", "Headline", "Everything we own."),
        Field("lead", "Below the headline", "{items} things, drawn to one scale. Every price covers up to {included_days} days from delivery to pickup, and it is the same for everybody.", TEXT, 300),
        Field("note", "Last lines", "Not sure what you need? Draw the event, and the list writes itself.", TEXT, 300),
    ), "/rentals"),
    PageFact("event-ideas", "Event ideas", (
        *head("Six event ideas with a plan and a price | Foldwell", "A garden wedding for 120, a picnic for 200, a birthday for 40 and three more. Every idea is a complete plan to scale, with its price."),
        Field("headline", "Headline", "Six parties to copy."),
        Field("lead", "Below the headline", "Each one is a complete plan: drawn to scale, checked against our stock and added up with tax. Open it with your own number of guests, and everything follows.", TEXT, 300),
    ), "/event-ideas"),
    PageFact("areas", "Service area", (
        *head("Where we deliver in San Diego County | Foldwell", "Eight towns from La Jolla to Julian, each with its delivery price, its ground, its wind and a plan that fits the place."),
        Field("headline", "Headline", "As far as the apple trees."),
        Field("lead", "Below the headline", "Our warehouse stands in the middle of San Diego. From there the trucks go to the beach, to the valleys and up to Julian. Every town has its own ground and its own wind, so every town has its own page.", TEXT, 400),
        Field("outside", "Other towns, headline", "Your town is not on the list?"),
        Field("outside_text", "Other towns, text", "Write to us anyway. If a truck can be there and back in one day, we will find a price.", TEXT, 300),
    ), "/areas"),
    PageFact("how-it-works", "How it works", (
        *head("How it works, from the drawing to the last chair | Foldwell", "Draw, book, change your mind, pay the rest, celebrate. What happens on which day, and what we need from you."),
        Field("headline", "Headline", "What happens when."),
        Field("lead", "Below the headline", "The life of one event, drawn along a measuring line. The long empty part in the middle is normal. Nothing happens there, and that is the idea.", TEXT, 300),
        *step(1, "You draw", "Four answers give you a plan to scale. Move things around for as long as you like. Nobody asks for your email address."),
        *step(2, "You book", "We check the stock and hold everything for {hold_minutes} minutes, so you can write down the address and sign in peace. With the deposit of {deposit} the day is yours."),
        *step(3, "You change your mind", "Twelve more guests, no second bar, a larger tent after all. Change the drawing, look at the new price and send it to us. The office answers."),
        *step(4, "You pay the rest", "We remind you three days before. From then on the list is fixed, and the warehouse begins to pack."),
        *step(5, "We build", "The crew comes in the morning or in the afternoon. Tent, floor, stage and lights are our work. Tables and chairs too, if you have asked for it."),
        *step(6, "You celebrate", "We are not there, and that is how it should be."),
        *step(7, "We take it home", "Nothing has to be washed. Somebody signs, and the truck leaves with everything that was on the drawing."),
        *step(8, "The last page", "We count every fork that is not ours too. Then you get the final invoice. Usually it says that nothing is open."),
        Field("prepare", "What we need, headline", "Four things before the truck comes"),
        Field("prepare_list", "What we need, one point per line", "A free way of 3 ft from the truck to the place\nSomebody who shows us where everything goes\nMarks where water pipes and cables run in the ground\nA dry lawn, so please no sprinklers on the day before", LIST, 600),
    ), "/how-it-works"),
    PageFact("prices-and-terms", "Prices and terms", (
        *head("Prices and terms in plain words | Foldwell", "Every rule behind our prices: days, setup, delivery per town, deposit of {deposit}, cancellation and tax. No fees that appear later."),
        Field("headline", "Headline", "No price on request."),
        Field("lead", "Below the headline", "You see every price before you tell us your name. These are all the rules behind them, and there is no other page with smaller letters.", TEXT, 300),
        Field("days", "Days, headline", "One price for {included_days} days"),
        Field("setup", "Setup, headline", "What setting up costs"),
        Field("delivery", "Delivery, headline", "One price for every town"),
        Field("payment", "Payment, headline", "When you pay"),
        Field("extras", "Extras, headline", "Only if you want it"),
        Field("cancel", "Cancellation, headline", "If it does not happen"),
        Field("contract", "Contract, headline", "The whole contract"),
        Field("contract_text", "Contract, text", "These are the terms you sign, filled in for an event on {example_day}.", TEXT, 300),
        Field("lawyer", "Note about the terms", "These terms were written for a concept project. A real company shows its terms to a lawyer first.", TEXT, 300),
    ), "/prices-and-terms"),
    PageFact("questions", "Questions", (
        *head("Questions and short answers | Foldwell", "Rain, wind, wet grass, more guests, broken glasses: short answers from the people who carry the tents."),
        Field("headline", "Headline", "Ask us something."),
        Field("lead", "Below the headline", "Short answers from the people who carry the tents. Type a question, or look through the list.", TEXT, 300),
        Field("nothing", "When nothing fits", "I can't find this in our guide.", TEXT, 200),
        Field("own_order", "Questions about an order", "This sounds like a question about your own event. Your plan, your payments and your messages are on your event page.", TEXT, 300),
    ), "/questions"),
    PageFact("contact", "Contact", (
        *head("Write to us or call | Foldwell", "Call {phone} or write to us. {hours}. For events with more than 300 guests a person draws the plan with you."),
        Field("headline", "Headline", "Tell us about it."),
        Field("lead", "Below the headline", "What do you plan, when and where? Write as you speak. We answer on the same working day.", TEXT, 300),
        Field("large", "More than 300 guests", "More than 300 guests need more than one drawing. Send us your numbers, and somebody from the office plans it with you.", TEXT, 300),
        Field("thanks", "After sending, headline", "It is on our table."),
        Field("thanks_text", "After sending, text", "You will hear from us on the same working day. If it is urgent, call {phone}.", TEXT, 300),
    ), "/contact"),
    PageFact("privacy", "Privacy", (
        *head("Privacy, in words you can read | Foldwell", "What we store, why and for how long. One cookie for your session and one for day or evening, no tracking."),
        Field("headline", "Headline", "What we know about you."),
        Field("lead", "Below the headline", "As little as possible. You can draw events all day long, and we do not know who you are.", TEXT, 300),
        Field("plans", "Drawings", "A drawing is stored only when you save, share or book it. Its link cannot be guessed. Everybody who has the link can see the plan, but not your name.", TEXT, 500),
        Field("booking", "Bookings", "When you book, we store your name, email address, phone number, the address of the event and your signature. We need them for the delivery and for the invoice. The crew sees them only from the day before their stop until the day after it.", TEXT, 500),
        Field("payment", "Payments", "The payment page belongs to the payment provider. Card numbers never reach our server, we only learn whether a payment has worked.", TEXT, 500),
        Field("cookies", "Cookies", "One cookie keeps you signed in, one remembers day or evening. There is no tracking, no advertising and no counter, so there is no banner to click away.", TEXT, 500),
        Field("assistant", "Messages and the assistant", "A program may read your message first and mark the date and the number of guests for the office. Before that, names, email addresses, phone numbers and streets are taken out. A person reads every message and answers it.", TEXT, 500),
        Field("rights", "Your rights", "Ask us what we have stored about you, and we send it to you. Ask us to delete it, and we do, except for invoices that the law wants us to keep. One email to {email} is enough.", TEXT, 500),
    ), "/privacy"),
    PageFact("about", "About this project", (
        *head("About this concept project | Foldwell", "Foldwell does not exist. It is a concept project by TabaTab that shows how one drawing can run a rental company, from the website to the truck."),
        Field("headline", "Headline", "This company does not exist."),
        Field("lead", "Below the headline", "Foldwell is a concept project by TabaTab. The people, the orders and the parties are invented. The software is real, and you can use every part of it.", TEXT, 400),
        Field("why", "The problem", "Most rental companies work with a website, a spreadsheet, a calendar and a lot of phone calls. The same list is typed four times: for the offer, for the contract, for the truck and for the invoice. Every time, a chair can get lost.", TEXT, 700),
        Field("idea", "The idea", "Here the customer draws the event, and the drawing is the list. Price, stock, contract, load list and setup plan are read from it. So they can never say different things.", TEXT, 700),
    ), "/about-this-project"),
]  # fmt: skip


# ---------------------------------------------------------------- event ideas


@dataclass(frozen=True, slots=True)
class IdeaFact:
    code: str
    slug: str
    name: str
    summary: str
    story: str
    evening: str
    tips: tuple[str, ...]
    answers: dict[str, Any] = field(default_factory=dict)


IDEAS = [
    IdeaFact(
        "wedding", "garden-wedding", "Garden wedding for 120",
        "Fifteen round tables under one striped roof, a bar for the thirsty and a dance floor under the open sky.",
        "The tables stand 12 ft apart, so a grandmother with a walking stick and a waiter with six plates can pass each other. The dance floor lies outside, "
        "because people who dance need air, and people who talk need quiet.\n\n"
        "Bar and buffet stand far apart. That way there are two short queues instead of one long one.",
        "When the sun is gone, everything around the tent is dark, and it looks twice as large. The light strings show where the dancing is.",
        (
            "Put the bar where its queue does not cross the dance floor",
            "Order five chairs more than guests, somebody always brings a cousin",
            "In June it gets dark at half past eight. Ask the band to be ready by then",
        ),
        {"kind": "garden-wedding", "guests": 120, "zip": "92024", "ground": "grass"},
    ),
    IdeaFact(
        "picnic", "company-picnic", "Company picnic for 200",
        "Long tables where departments get mixed up, plenty of shade and a bar that nobody has to look for.",
        "At a round table people sit with those they know. At a long table they sit with whoever is left. For a company that is the better party.\n\n"
        "The high tables with umbrellas are for everybody who wants to stand, and for the one phone call that cannot wait.",
        "A picnic often ends when the coffee is gone. Leave the light strings on, and it does not.",
        (
            "Monday to Thursday costs {weekday_less} less, and more colleagues have time",
            "On a parking lot the tent stands on weights. Choose asphalt in the planner, and the price follows",
            "Plan one drink tub for every 60 people, on a hot day two",
        ),
        {"kind": "company-picnic", "guests": 200, "zip": "92008", "ground": "grass"},
    ),
    IdeaFact(
        "birthday", "backyard-birthday", "Backyard birthday for 40",
        "One tent, five long tables and a small dance floor. It fits into many backyards.",
        "Forty people are a good number. Everybody can hear the speech, and nobody can hide from the dishes.\n\n"
        "Nobody knows how large their own yard is. Measure it once, type in both numbers, and the drawing shows whether everything fits.",
        "The neighbors see a lantern as large as a garage. Invite them.",
        (
            "Measure the gate. A tent bag needs 3 ft, a round table 5",
            "Leave 5 ft between the tent and the fence, for the ropes and for the crew",
            "Put the cake on its own small table, away from the balloons",
        ),
        {"kind": "backyard-birthday", "guests": 40, "zip": "91910", "ground": "concrete"},
    ),
    IdeaFact(
        "festival", "school-festival", "School festival for 300",
        "Rows of chairs in front of a stage, shade over all of them, and a wide aisle for late parents.",
        "Three hundred chairs sound like a lot of work. It is 30 stacks of ten, and our crew has them in rows before the first bus arrives.\n\n"
        "The rows are 3 ft apart. That is enough to get up for the wrong child and sit down again.",
        "For the evening show, switch off the light in the tent and leave it on the stage. Then even the back row sees who forgot the text.",
        (
            "The places for wheelchairs lie along the ways. Keep them free until the first song",
            "Bring power from the building. If there is none, a generator stands 20 ft away",
            "Ask the school about the fire lane before you decide where the tent stands",
        ),
        {"kind": "school-festival", "guests": 300, "zip": "92065", "ground": "gravel"},
    ),
    IdeaFact(
        "lunch", "conference-lunch", "Conference lunch for 80",
        "Eighty people eat in an hour and hear a short speech. Everything stands on a parking lot.",
        "A good lunch is a question of ways. The buffet stands free, so people take their food from both sides, and the queue is half as long.\n\n"
        "The small stage is not for a show. It is there so that the last table can see who is speaking.",
        "If the lunch becomes a dinner, add lanterns and move the speech to a time before the dessert.",
        (
            "Place the buffet away from the stage. Plates are louder than people think",
            "Close the parking spaces on the evening before",
            "Monday to Thursday costs {weekday_less} less",
        ),
        {"kind": "conference-lunch", "guests": 80, "zip": "92009", "ground": "asphalt"},
    ),
    IdeaFact(
        "gala", "evening-gala", "Evening gala for 160",
        "Round tables with cloths to the ground, a stage for the band, one long bar and light strings over the dancers.",
        "This plan is made for the hours after sunset. The tent glows, the band stands in the light, and between them there is a dance floor that is never quite large enough.\n\n"
        "The bar is long enough for three people who pour. With a short bar, everybody talks about the bar.",
        "Turn the switch to evening. This is what the plan looks like at ten o’clock.",
        (
            "Let the band arrive two hours before the guests, never at the same time",
            "The heaters stand at the high tables. Like that, the smokers stay away from the tent door",
            "A pickup after 10 pm costs {late_pickup} more and saves you a second day",
        ),
        {"kind": "evening-gala", "guests": 160, "zip": "92118", "ground": "grass"},
    ),
]  # fmt: skip


def idea_page(idea: IdeaFact) -> PageFact:
    return PageFact(f"idea/{idea.code}", idea.name, (
        *head(f"{idea.name}, plan and price | Foldwell", idea.summary),
        Field("name", "Name", idea.name, most=60),
        Field("summary", "One or two sentences", idea.summary, TEXT, 200),
        Field("story", "Why it is drawn like this", idea.story, TEXT, 1200),
        Field("evening", "In the evening", idea.evening, TEXT, 400),
        Field("tips", "Good to know, one point per line", "\n".join(idea.tips), LIST, 600),
        Field("picture", "Own picture instead of the paper model", "", PICTURE),
    ))  # fmt: skip


def area_page(place: PlaceFact) -> PageFact:
    text = place.content
    return PageFact(f"area/{place.slug}", place.name, (
        *head(f"Tent and party rental in {place.name} | Foldwell", text["summary"] + " Delivery price, time windows and a plan that fits the place."),
        Field("summary", "One sentence", text["summary"], TEXT, 160),
        Field("intro", "First paragraph", text["intro"], TEXT, 600),
        Field("ground", "The ground", text["ground"], TEXT, 500),
        Field("wind", "The wind", text["wind"], TEXT, 500),
        Field("window", "The best time", text["window"], TEXT, 500),
        Field("watch", "Before we come, one point per line", "\n".join(text["watch"]), LIST, 500),
        Field("plan_text", "Below the plan", text["plan_text"], TEXT, 300),
        Field("picture", "Own picture instead of the paper model", "", PICTURE),
    ))  # fmt: skip


ALL_PAGES: dict[str, PageFact] = {page.key: page for page in [*PAGES, *map(idea_page, IDEAS), *map(area_page, PLACES)]}
