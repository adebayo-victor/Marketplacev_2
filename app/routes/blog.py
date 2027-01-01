from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app import db
from app.models import BlogFront, Post, Follow # 👈 Ensure Follow is imported
from datetime import datetime, timedelta

blog_bp = Blueprint('blog', __name__)

# -------------------------------------------------------------
# 🌐 DISCOVER FEED
# -------------------------------------------------------------
@blog_bp.route('/discover')
def discover():
    tab = request.args.get('tab', 'latest')
    page = request.args.get('page', 1, type=int)

    query = Post.query.join(BlogFront).filter(Post.visibility == 'public')

    if tab == 'articles':
        query = query.filter(Post.post_type == 'article')
    elif tab == 'trending':
        seven_days_ago = datetime.utcnow() - timedelta(days=7)
        query = query.filter(Post.created_at >= seven_days_ago)
    elif tab == 'following':
        if not current_user.is_authenticated:
            return redirect(url_for('auth.login'))
        followed_ids = [f.followed_id for f in Follow.query.filter_by(follower_id=current_user.id).all()]
        if not followed_ids:
            query = query.filter(Post.id == -1) 
        else:
            query = query.filter(Post.blog_front_id.in_(followed_ids))

    posts = query.order_by(Post.is_pinned.desc(), Post.created_at.desc()).paginate(
        page=page, per_page=10, error_out=False
    )
    return render_template('blog/discover.html', posts=posts, current_tab=tab)

# -------------------------------------------------------------
# ✨ CREATE BLOG FRONT
# -------------------------------------------------------------
@blog_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_blog_front():
    if current_user.blog_front:
        return redirect(url_for('blog.view_blog', slug=current_user.blog_front.slug))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        slug = request.form.get('slug', '').strip().lower().replace(' ', '-')
        category = request.form.get('category', 'General').strip()
        bio = request.form.get('bio', '').strip()

        if not name or not slug:
            flash('Name and Username (slug) are required.', 'danger')
            return render_template('blog/create.html')

        if BlogFront.query.filter_by(slug=slug).first():
            flash('That username is already taken.', 'warning')
            return render_template('blog/create.html')

        new_blog = BlogFront(
            user_id=current_user.id,
            name=name,
            slug=slug,
            category=category,
            bio=bio
        )
        db.session.add(new_blog)
        db.session.commit()
        flash('🎉 Your Blog Front is live!', 'success')
        return redirect(url_for('blog.view_blog', slug=slug))

    return render_template('blog/create.html')

# -------------------------------------------------------------
# 👁️ VIEW BLOG PROFILE (Updated to pass 'is_following')
# -------------------------------------------------------------
@blog_bp.route('/<slug>')
def view_blog(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    
    # Check if current user is following this blog
    is_following = False
    if current_user.is_authenticated:
        is_following = Follow.query.filter_by(follower_id=current_user.id, followed_id=blog.id).first() is not None

    if current_user.is_authenticated and current_user.id == blog.user_id:
        posts = blog.posts.order_by(Post.is_pinned.desc(), Post.created_at.desc()).all()
    else:
        posts = blog.posts.filter_by(visibility='public').order_by(Post.is_pinned.desc(), Post.created_at.desc()).all()
    
    return render_template('blog/view.html', blog=blog, posts=posts, is_following=is_following)

# -------------------------------------------------------------
# 📝 CREATE POST
# -------------------------------------------------------------
@blog_bp.route('/<slug>/post/new', methods=['GET', 'POST'])
@login_required
def create_post(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    if current_user.id != blog.user_id:
        abort(403)

    if request.method == 'POST':
        post_type = request.form.get('post_type', 'short')
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        visibility = request.form.get('visibility', 'public')

        if post_type == 'article' and not title:
            flash('Articles must have a title.', 'danger')
            return render_template('blog/post_create.html', blog=blog)
        if not content:
            flash('Post content cannot be empty.', 'danger')
            return render_template('blog/post_create.html', blog=blog)

        new_post = Post(
            blog_front_id=blog.id,
            post_type=post_type,
            title=title if title else None,
            content=content,
            visibility=visibility
        )
        db.session.add(new_post)
        db.session.commit()
        flash('✨ Post published successfully!', 'success')
        return redirect(url_for('blog.view_blog', slug=blog.slug))

    return render_template('blog/post_create.html', blog=blog)

# -------------------------------------------------------------
# 🤝 NEW: FOLLOW / UNFOLLOW ACTION
# -------------------------------------------------------------
@blog_bp.route('/<slug>/follow', methods=['POST'])
@login_required
def toggle_follow(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    
    if current_user.id == blog.user_id:
        flash("You can't follow your own blog!", 'warning')
        return redirect(url_for('blog.view_blog', slug=slug))

    existing_follow = Follow.query.filter_by(follower_id=current_user.id, followed_id=blog.id).first()
    
    if existing_follow:
        db.session.delete(existing_follow)
        flash(f'Unfollowed {blog.name}', 'info')
    else:
        new_follow = Follow(follower_id=current_user.id, followed_id=blog.id)
        db.session.add(new_follow)
        flash(f'Now following {blog.name}! 🎉', 'success')

    db.session.commit()
    return redirect(url_for('blog.view_blog', slug=slug))
