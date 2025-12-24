from fastapi import FastAPI, Request, Form, Depends, HTTPException, Cookie
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, text, Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import sessionmaker, relationship
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime
app = FastAPI()

app.mount("/assets", StaticFiles(directory="assets"), name="assets")

templates = Jinja2Templates(directory="templates")

engine = create_engine("postgresql+psycopg2://postgres:admin@localhost:5432/infostock_db")
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True)
    password = Column(String) 

class Article(Base):
    __tablename__ = "articles"
    id = Column(Integer, primary_key=True)
    title = Column(String)
    slug = Column(String, unique=True)
    content = Column(Text)
    category = Column(String)
    image = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    reviews = relationship("Review", back_populates="article")

class SuccessStory(Base):
    __tablename__ = "success_stories"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    text = Column(Text)
    photo = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Review(Base):
    __tablename__ = "reviews"
    id = Column(Integer, primary_key=True)
    text = Column(Text)
    article_id = Column(Integer, ForeignKey("articles.id"))
    user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)

    article = relationship("Article", back_populates="reviews")
    user = relationship("User")


Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(current_user: str = Cookie(None), db=Depends(get_db)):
    if not current_user:
        return None
    user = db.query(User).filter(User.username == current_user).first()
    return user

ADMIN_PASSWORD = "admin"  

@app.get("/admin", response_class=HTMLResponse)
async def admin_page(request: Request, current_user: str = Cookie(None)):
    return templates.TemplateResponse("admin.html", {"request": request})

@app.post("/admin/add-article")
async def admin_add_article(
    password: str = Form(),
    title: str = Form(),
    slug: str = Form(),
    content: str = Form(),
    category: str = Form(),
    image: str = Form(None),
    db=Depends(get_db)
):
    if password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Неправильный пароль")

    existing = db.execute(text("SELECT id FROM articles WHERE slug = :slug"), {"slug": slug}).fetchone()
    if existing:
        return {"success": False, "error": "Статья с таким slug уже существует"}
    
    db.execute(text("""
        INSERT INTO articles (title, slug, content, category, image, created_at)
        VALUES (:title, :slug, :content, :category, :image, :created_at)
    """), {
        "title": title,
        "slug": slug,
        "content": content,
        "category": category,
        "image": image or "",
        "created_at": datetime.utcnow()
    })
    db.commit()
    response = RedirectResponse(url="/admin", status_code=303 )
    return response
@app.post("/admin/add-story")
async def admin_add_story(
    password: str = Form(),
    name: str = Form(),
    story_text: str = Form(...), 
    photo: str = Form(None),
    db=Depends(get_db)
):
    if password != ADMIN_PASSWORD:
        raise HTTPException(status_code=401, detail="Неправильный пароль")
    
    if not name.strip():
        name = "Аноним"  
    
    if not story_text.strip():
        return RedirectResponse(url="/admin?error=Текст истории обязателен", status_code=303)
    
    db.execute(text("""
        INSERT INTO success_stories (name, text, photo, created_at)
        VALUES (:name, :text, :photo, :created_at)
    """), {
        "name": name.strip(),
        "text": story_text.strip(),
        "photo": photo or "",
        "created_at": datetime.utcnow()
    })
    db.commit()
    
    return RedirectResponse(url="/admin?success=История добавлена!", status_code=303)
@app.get("/", response_class=HTMLResponse)
async def home(request: Request, db=Depends(get_db)):
    user = get_current_user(current_user=request.cookies.get("current_user"), db=db)
    return templates.TemplateResponse("index.html", {"request": request, "user": user})

async def category_page(request: Request, category: str, template_name: str, db=Depends(get_db)):
    articles = db.execute(
        text("SELECT * FROM articles WHERE category = :cat ORDER BY created_at DESC"),
        {"cat": category}
    ).fetchall()
    articles = [dict(row._mapping) for row in articles]
    user = get_current_user(current_user=request.cookies.get("current_user"), db=db)
    return templates.TemplateResponse(template_name, {"request": request, "articles": articles, "user": user, "category_title": category.capitalize()})

@app.get("/pitanie")
async def pitanie(request: Request, db=Depends(get_db)):
    return await category_page(request, "pitanie", "pitalka.html", db)

@app.get("/fitnes")
async def fitnes(request: Request, db=Depends(get_db)):
    return await category_page(request, "fitnes", "fitness.html", db)

@app.get("/psihologiya")
async def psihologiya(request: Request, db=Depends(get_db)):
    return await category_page(request, "psihologiya", "psih.html", db)

@app.get("/blog")
async def blog(request: Request, db=Depends(get_db)):
    return await category_page(request, "blog", "blog.html", db)
@app.get("/uspeh", response_class=HTMLResponse)
async def uspeh(request: Request, db=Depends(get_db)):
    stories = db.execute(text("SELECT * FROM success_stories ORDER BY created_at DESC")).fetchall()
    stories = [dict(row._mapping) for row in stories]
    user = get_current_user(current_user=request.cookies.get("current_user"), db=db)
    return templates.TemplateResponse("uspeh.html", {"request": request, "stories": stories, "user": user})
@app.post("/uspeh/add-story")
async def add_success_story_from_user(
    request: Request,
    story_text: str = Form(...),
    name: str = Form(None),
    photo: str = Form(None),
    db=Depends(get_db)
):
    current_username = request.cookies.get("current_user")
    if not current_username:
        raise HTTPException(status_code=401, detail="Нужно войти")

    if not story_text.strip():
        return RedirectResponse(url="/uspeh", status_code=303)

    story_name = name.strip() if name and name.strip() else current_username

    db.execute(text("""
        INSERT INTO success_stories (name, text, photo, created_at)
        VALUES (:name, :text, :photo, :created_at)
    """), {
        "name": story_name,
        "text": story_text.strip(), 
        "photo": photo or "",
        "created_at": datetime.utcnow()
    })
    db.commit()
    
    return RedirectResponse(url="/uspeh", status_code=303)
@app.get("/article/{slug}", response_class=HTMLResponse)
async def article_detail(request: Request, slug: str, db=Depends(get_db)):
    article_row = db.execute(text("SELECT * FROM articles WHERE slug = :slug"), {"slug": slug}).fetchone()
    if not article_row:
        raise HTTPException(status_code=404, detail="Статья не найдена")
    article = dict(article_row._mapping)
    
    reviews = db.execute(text("""
        SELECT r.*, u.username 
        FROM reviews r 
        JOIN users u ON r.user_id = u.id 
        WHERE r.article_id = :id 
        ORDER BY r.created_at DESC
    """), {"id": article["id"]}).fetchall()
    reviews = [dict(row._mapping) for row in reviews]
    
    user = get_current_user(current_user=request.cookies.get("current_user"), db=db)
    return templates.TemplateResponse("article_detail.html", {
        "request": request, 
        "article": article, 
        "reviews": reviews, 
        "user": user
    })

@app.get("/api/me")
async def api_me(current_user: str = Cookie(None)):
    if current_user:
        return {"logged_in": True, "username": current_user}
    return {"logged_in": False}

@app.post("/api/register")
async def api_register(username: str = Form(), password: str = Form(), db=Depends(get_db)):
    if db.query(User).filter(User.username == username).first():
        return JSONResponse(content={"success": False, "error": "Это имя уже занято 😔"})
    
    new_user = User(username=username, password=password)
    db.add(new_user)
    db.commit()
    
    response = JSONResponse(content={"success": True, "username": username})
    response.set_cookie(key="current_user", value=username, httponly=True, samesite="lax")
    return response

@app.post("/api/login")
async def api_login(username: str = Form(), password: str = Form(), db=Depends(get_db)):
    user = db.query(User).filter(User.username == username).first()
    if not user or user.password != password:
        return JSONResponse(content={"success": False, "error": "Неверное имя или пароль 😔"})
    
    response = JSONResponse(content={"success": True, "username": username})
    response.set_cookie(key="current_user", value=username, httponly=True, samesite="lax")
    return response

@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/")
    response.delete_cookie("current_user")
    return response


@app.post("/article/{slug}/review")
async def add_review(slug: str, text: str = Form(), request: Request = None, db=Depends(get_db)):
    current_username = request.cookies.get("current_user")
    if not current_username:
        raise HTTPException(status_code=401, detail="Нужно войти")
    
    user = db.query(User).filter(User.username == current_username).first()
    if not user:
        raise HTTPException(status_code=401)
    
    article_row = db.execute(text("SELECT id FROM articles WHERE slug = :slug"), {"slug": slug}).fetchone()
    if not article_row:
        raise HTTPException(status_code=404)
    
    review = Review(text=text, article_id=article_row.id, user_id=user.id)
    db.add(review)
    db.commit()
    return RedirectResponse(url=f"/article/{slug}", status_code=303)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)