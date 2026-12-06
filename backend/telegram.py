import asyncio
import os
import logging
from datetime import timedelta
from telethon import TelegramClient, events, errors
from telethon.tl.types import MessageEntityTextUrl, MessageEntityUrl
from sqlalchemy import select
from .db import DATA, Session, Channel, config, SETTINGS, now
from .service import ingest, broadcast, reminders
log=logging.getLogger("internradar")
class TelegramService:
    def __init__(self):
        self.client=None
        self.phone=None
        self.phone_hash=None
        self.lock=asyncio.Lock()
        self.auth_lock=asyncio.Lock()
        self.error=None
        self.wait_until=None
        self.syncing=False
        self.task=None
    async def connect(self):
        if self.client and self.client.is_connected(): return self.client
        api_id,api_hash=os.getenv("TELEGRAM_API_ID"),os.getenv("TELEGRAM_API_HASH")
        if not api_id or not api_hash: return None
        if not self.client:
            self.client=TelegramClient(str(DATA/"telegram"),int(api_id),api_hash,connection_retries=5,retry_delay=5,flood_sleep_threshold=0)
            self.client.add_event_handler(self.new_message,events.NewMessage())
        await self.client.connect()
        return self.client
    async def status(self):
        c=self.client
        authenticated=bool(c and c.is_connected() and await c.is_user_authorized())
        return {"configured":bool(os.getenv("TELEGRAM_API_ID") and os.getenv("TELEGRAM_API_HASH")),"connected":authenticated,"syncing":self.syncing,"error":self.error,"retry_after":self.wait_until.isoformat()+"Z" if self.wait_until else None}
    async def discover(self):
        client=await self.connect()
        if not client or not await client.is_user_authorized(): raise ValueError("Authenticate Telegram first.")
        with Session() as db:
            async for dialog in client.iter_dialogs():
                if not (dialog.is_group or dialog.is_channel): continue
                row=db.get(Channel,dialog.id)
                username=getattr(dialog.entity,"username",None)
                if not row: db.add(Channel(id=dialog.id,name=dialog.name,username=username,enabled=False))
                else: row.name,row.username=dialog.name,username
            db.commit()
    async def process(self,channel,message):
        urls=[]
        for entity,inner in message.get_entities_text():
            if isinstance(entity,MessageEntityTextUrl): urls.append(entity.url)
            elif isinstance(entity,MessageEntityUrl): urls.append(inner)
        for row in message.buttons or []:
            for button in row:
                if getattr(button,"url",None): urls.append(button.url)
        link=f"https://t.me/{channel.username}/{message.id}" if channel.username else None
        with Session() as db:
            current=db.get(Channel,channel.id)
            if not current or not current.enabled or message.id<=current.checkpoint: return
            created,dup=ingest(db,message.message or "",channel.id,channel.name,message.id,link,urls,message.date.replace(tzinfo=None))
            current.processed+=1
            current.duplicates+=dup
            current.checkpoint=message.id
            current.last_sync=now()
            db.commit()
        if created: await broadcast("opportunities",created)
    async def new_message(self,event):
        with Session() as db:
            row=db.get(Channel,event.chat_id)
            enabled=bool(row and row.enabled)
        if enabled: await self.sync(channel_id=event.chat_id)
    async def sync(self,channel_id=None,days=None):
        if self.lock.locked(): return {"message":"Synchronization already in progress"}
        if self.wait_until and now()<self.wait_until: return {"message":"Telegram rate limit active","retry_after":self.wait_until.isoformat()+"Z"}
        async with self.lock:
            self.syncing=True
            try:
                client=await self.connect()
                if not client or not await client.is_user_authorized(): return {"message":"Connect Telegram in Settings to begin"}
                with Session() as db:
                    channels=list(db.scalars(select(Channel).where(Channel.enabled==True)))
                    settings=config(db,"settings",SETTINGS)
                for channel in channels:
                    if channel_id and channel.id!=channel_id: continue
                    checkpoint=channel.checkpoint
                    history_days=days if days is not None else settings["import_days"]
                    cutoff=now()-timedelta(days=history_days) if not checkpoint and history_days else None
                    try:
                        kwargs={"min_id":checkpoint,"reverse":True}
                        if cutoff: kwargs["offset_date"]=cutoff
                        async for message in client.iter_messages(channel.id,**kwargs): await self.process(channel,message)
                        with Session() as db:
                            row=db.get(Channel,channel.id)
                            row.last_sync=now()
                            db.commit()
                    except errors.FloodWaitError as e:
                        self.wait_until=now()+timedelta(seconds=e.seconds)
                        self.error=f"Telegram rate limited synchronization. Retrying after {e.seconds} seconds."
                        break
                else:
                    self.error=None
                    self.wait_until=None
                await broadcast("sync")
                return {"message":self.error or "Synchronization complete"}
            except Exception as e:
                self.error="Synchronization failed ("+type(e).__name__+"). Check connection and try again."
                log.warning('{"event":"telegram_sync_failed","type":"%s"}',type(e).__name__)
                return {"message":self.error}
            finally: self.syncing=False
    async def worker(self):
        while True:
            try:
                await self.sync()
                reminders()
                await broadcast("refresh")
                with Session() as db: minutes=config(db,"settings",SETTINGS)["sync_minutes"]
                await asyncio.sleep(max(1,minutes)*60)
            except asyncio.CancelledError: return
            except Exception as e:
                log.warning('{"event":"worker_retry","type":"%s"}',type(e).__name__)
                await asyncio.sleep(30)
    async def close(self):
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task,return_exceptions=True)
        if self.client: await self.client.disconnect()
telegram=TelegramService()

