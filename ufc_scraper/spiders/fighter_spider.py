import scrapy
from ..items import FighterItem
from ..parsers.fighter_parser import parse_fighter_profile
from ..services.supabase_manager import SupabaseManager


def has_value(value) -> bool:
    if isinstance(value, dict):
        return any(v is not None for v in value.values())
    return value is not None


class FighterSpider(scrapy.Spider):
    name = "fighter"
    allowed_domains = ["tapology.com"]

    def __init__(self, *args, **kwargs):
        super(FighterSpider, self).__init__(*args, **kwargs)
        self.mode = kwargs.get('mode', 'single')
        self.fighter_id: str | None = kwargs.get('fighter_id')
        self.target_url: str | None = kwargs.get('profile_url')

    async def start(self):
        if self.mode == 'backfill':
            fighters = await SupabaseManager().get_fighters_with_missing_bio()
            for fighter in fighters:
                self.logger.info(f"[BACKFILL] Fighter {fighter['fighter_id']} is missing {fighter['missing_fields']}. Scheduling profile scrape.")
                yield scrapy.Request(
                    url=fighter["profile_url"],
                    callback=self.parse_missing_bio,
                    cb_kwargs={"fighter_id": fighter["fighter_id"], "missing_fields": fighter["missing_fields"]},
                    dont_filter=True
                )

        elif self.target_url and self.fighter_id:
            self.logger.info(f"Starting scrape for Fighter ID: {self.fighter_id}")
            yield scrapy.Request(
                url=self.target_url,
                callback=parse_fighter_profile,
                cb_kwargs={"fighter_id": self.fighter_id},
                dont_filter=True
            )
        else:
            self.logger.error("Missing required arguments! Usage: scrapy crawl fighter -a profile_url=... -a fighter_id=... "
                              "or scrapy crawl fighter -a mode=backfill")

    def parse_missing_bio(self, response, fighter_id, missing_fields):
        profile = parse_fighter_profile(response, fighter_id)
        found = {field: getattr(profile, field) for field in missing_fields if has_value(getattr(profile, field))}

        if not found:
            self.logger.info(f"[BACKFILL] Source still has no {missing_fields} for fighter {fighter_id}.")
            return

        self.logger.info(f"[BACKFILL] Filling {list(found)} for fighter {fighter_id}.")
        yield FighterItem(item_type="fighter_update", fighter_id=fighter_id, **found)
