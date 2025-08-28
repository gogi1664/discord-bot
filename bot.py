# -*- coding: utf-8 -*-
"""
간결한 Discord 봇: 후원 / 뽑기 / 라이어게임
- 1인 참가 테스트용 자동 진행
- DM 안내 강화, 자동 설명 & 투표
"""

import os, random, discord, asyncio
from discord.ext import commands
from typing import Dict, List, Optional
from collections import Counter

ALLOWED_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
BASE_DIR = os.getcwd()
DONATE_DIR = os.path.join(BASE_DIR, "images", "donate")
SLOT_DIR = os.path.join(BASE_DIR, "images", "slot")
TOKEN_FILE = os.path.join(BASE_DIR, "bot_token.txt")

points: Dict[int,int] = {}
liar_sessions: Dict[int,Dict] = {}

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

# -----------------------------
# 유틸
# -----------------------------
def list_images(folder: str) -> List[str]:
    if not os.path.isdir(folder): 
        return []
    return [os.path.join(folder,f) for f in sorted(os.listdir(folder)) if os.path.splitext(f)[1].lower() in ALLOWED_EXTS]

def pick_random_image(folder: str) -> Optional[str]:
    imgs = list_images(folder)
    return os.path.abspath(random.choice(imgs)) if imgs else None

# -----------------------------
# 이벤트
# -----------------------------
@bot.event
async def on_ready():
    print(f"✅ 로그인 성공: {bot.user}")

@bot.event
async def on_message(msg: discord.Message):
    if not msg or getattr(msg.author,'bot',False): 
        return
    # 포인트 적립
    added = msg.content.count("똥") + msg.content.count("설사")*10
    if added:
        points[msg.author.id] = points.get(msg.author.id,0) + added
    # 라이어게임 설명 접수
    sess = liar_sessions.get(getattr(msg.channel,'id',None))
    if sess and sess.get('phase') == 'explain' and msg.author.id in sess.get('players',[]):
        c = msg.content.strip()
        if c.startswith(';;'):
            sess.setdefault('explanations',{})[msg.author.id] = c[2:].strip()
            await msg.channel.send(f"{msg.author.display_name} 님의 설명 접수되었습니다.")
            # 모든 설명 완료 시 투표 단계
            if len(sess['explanations']) >= len(sess['players']):
                await auto_vote(sess, msg.channel)
    await bot.process_commands(msg)

# -----------------------------
# 명령어
# -----------------------------
@bot.command(name="도움말")
async def help_cmd(ctx):
    await ctx.send("!도움말 | !잔액 | !충전 <금액> | !후원 <금액> [메시지] | !뽑기\n라이어게임: !라이어게임 -> !참가 -> ;;설명 -> !투표 @멘션 -> !지목결과 -> !추측 <단어>")

@bot.command(name="잔액", aliases=["포인트"])
async def balance_cmd(ctx):
    await ctx.send(f"💰 {ctx.author.display_name}님의 잔액: {points.get(ctx.author.id,0)} 코인")

@bot.command(name="충전")
async def charge_cmd(ctx,amount:int):
    if amount<=0: 
        await ctx.send("충전 금액은 1 이상") 
        return
    points[ctx.author.id] = points.get(ctx.author.id,0)+amount
    await ctx.send(f"{ctx.author.mention}님 +{amount}코인 충전. 잔액: {points[ctx.author.id]}")

@bot.command(name="후원")
async def donate_cmd(ctx,amount:int=None,*,note:str=""):
    if not amount or amount<=0:
        await ctx.send("⚠️ 사용법: !후원 <금액> [메시지]")
        return
    if points.get(ctx.author.id,0) < amount:
        await ctx.send(f"❌ 보유 코인 부족. 현재: {points.get(ctx.author.id,0)}")
        return
    
    points[ctx.author.id]-=amount
    img = pick_random_image(DONATE_DIR)
    msg = f"💸 {ctx.author.mention}님이 {amount}코인을 후원! 잔액: {points.get(ctx.author.id,0)}\n{note or '감사합니다!'}"

    try:
        if img and os.path.isfile(img):
            await ctx.send(msg, file=discord.File(img))
        else:
            await ctx.send(msg)
    except Exception as e:
        print("[이미지 전송 오류]", e)
        await ctx.send(msg + " (이미지 전송 실패)")

@bot.command(name="뽑기")
async def gacha_cmd(ctx):
    COST=5; uid=ctx.author.id
    if points.get(uid,0)<COST:
        await ctx.send(f"잔액 부족. {COST} 필요. 현재: {points.get(uid,0)}")
        return
    points[uid]-=COST
    pool=['jackpot']*2+['win_mid']*18+['win_small']*30+['lose']*50
    outcome=random.choice(pool)
    rewards={'jackpot':1000,'win_mid':200,'win_small':50,'lose':0}
    reward=rewards[outcome]; points[uid]+=reward if reward else 0
    roll=' | '.join(random.choice(['🍒','🍋','🍊','🍇','⭐','7️⃣']) for _ in range(3))
    texts={'jackpot':f"🎉 잭팟! +{reward}",'win_mid':f"✨ 당첨! +{reward}",'win_small':f"✅ 소당첨! +{reward}",'lose':"💤 꽝!"}
    msg=f"🎲 결과: {roll}\n{texts[outcome]}\n잔액: {points[uid]}"
    img=pick_random_image(os.path.join(SLOT_DIR,outcome)) or pick_random_image(SLOT_DIR)
    try: 
        if img and os.path.isfile(img):
            await ctx.send(msg, file=discord.File(img))
        else:
            await ctx.send(msg)
    except Exception as e:
        print("[이미지 전송 오류]", e)
        await ctx.send(msg+" (이미지 전송 실패)")

# -----------------------------
# 라이어게임
# -----------------------------
@bot.command(name="라이어게임")
async def start_liar_game(ctx):
    ch_id = ctx.channel.id
    if ch_id in liar_sessions:
        await ctx.send("이미 진행 중인 게임이 있습니다.")
        return
    liar_sessions[ch_id] = {'players': [], 'votes': {}, 'liar': None, 'word': None, 
                            'phase': 'join', 'explanations': {}, 'chooser': None}
    await ctx.send("🕵️‍♂️ 라이어게임 시작! 참가: `!참가` (1명이어도 진행 가능)")

@bot.command(name="참가")
async def join_liar_game(ctx):
    ch_id = ctx.channel.id
    sess = liar_sessions.get(ch_id)
    if not sess:
        await ctx.send("진행 중인 게임이 없습니다.")
        return
    uid = ctx.author.id
    if uid in sess['players']:
        await ctx.send("이미 참가했습니다.")
        return
    sess['players'].append(uid)
    await ctx.send(f"{ctx.author.display_name}님 참가! (총 {len(sess['players'])}명)")

    # 참가자 1명 이상이면 자동 진행
    if sess['phase'] == 'join' and len(sess['players']) >= 1:
        sess['phase'] = 'choose_word'
        sess['liar'] = random.choice(sess['players'])
        sess['explanations'] = {}
        citizens = [p for p in sess['players'] if p != sess['liar']]
        sess['chooser'] = random.choice(citizens) if citizens else sess['liar']

        # DM 안내
        chooser_member = ctx.guild.get_member(sess['chooser']) or await ctx.guild.fetch_member(sess['chooser'])
        if chooser_member:
            try:
                await chooser_member.send(
                    "📌 제시어를 정할 차례입니다.\n"
                    "`!제시어 <단어>` 를 3초 안에 입력하세요.\n"
                    "시간이 지나면 무작위 제시어가 선택됩니다."
                )
            except: pass
        await ctx.send("🕒 제시어를 정하는 중입니다... (1인 테스트용 빠른 진행)")

        # 3초 후 자동 선택
        async def auto_choose_word():
            await asyncio.sleep(3)
            if sess['phase'] != 'choose_word': return
            sess['word'] = random.choice(['사과','자동차','바다','고양이','영화','음악'])
            sess['phase'] = 'explain'
            # DM 안내
            for pid in sess['players']:
                try:
                    member = ctx.guild.get_member(pid) or await ctx.guild.fetch_member(pid)
                    if member:
                        if pid == sess['liar']:
                            await member.send("🤫 당신은 라이어입니다. 시민처럼 설명하세요.")
                        else:
                            await member.send(f"✅ 시민입니다. 제시어: {sess['word']}")
                except: pass
            await ctx.send(f"⌛ 제시어 자동 선택: {sess['word']} (1인도 자동 진행)")
            # 1인 게임 자동 설명 & 투표
            if len(sess['players']) == 1:
                pid = sess['players'][0]
                sess['explanations'][pid] = "자동 설명"
                await auto_vote(sess, ctx.channel)

        bot.loop.create_task(auto_choose_word())

async def auto_vote(sess, channel):
    sess['phase'] = 'vote'
    if len(sess['players']) == 1:
        pid = sess['players'][0]
        sess['votes'][pid] = pid
    counts = Counter(sess['votes'].values())
    liar_id = sess['liar']
    results = []
    for pid in sess['players']:
        role = '라이어' if pid == liar_id else '시민'
        vote_count = counts.get(pid,0)
        results.append(f"플레이어{pid}: {role}, 투표수 {vote_count}")
    await channel.send("📊 투표 결과:\n" + "\n".join(results))
    max_votes = max(counts.values()) if counts else 0
    liar_caught = liar_id in [pid for pid,cnt in counts.items() if cnt == max_votes]
    liar_name = f"플레이어{liar_id}"
    if liar_caught:
        await channel.send(f"🎉 라이어 {liar_name} 발각!")
    else:
        await channel.send(f"🤫 라이어 {liar_name} 정체 유지.")
    sess['phase'] = 'end'
    await channel.send("게임 종료")

# -----------------------------
# 봇 실행
# -----------------------------
if __name__ == "__main__":
    token = input("봇 토큰 입력: ").strip()
    try:
        bot.run(token)
    except discord.LoginFailure:
        print("❌ 잘못된 토큰")
    except Exception as e:
        import traceback
        print("[봇 실행 중 예외]")
        traceback.print_exc()
    finally:
        input("종료하려면 엔터 키를 누르세요...")
