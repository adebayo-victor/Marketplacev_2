import json
import os
import requests
from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import BlogFront, Post, Follow, PostReport, Product, Store
from datetime import datetime, timedelta

blog_bp = Blueprint('blog', __name__)

@blog_bp.route('/discover')
def discover():
    tab = request.args.get('tab', 'latest')
    page = request.args.get('page', 1, type=int)
    query = Post.query.join(BlogFront).filter(Post.visibility == 'public')

    if tab == 'articles': query = query.filter(Post.post_type == 'article')
    elif tab == 'trending':
        seven_days_ago = datetime.utcnow() - timedelta(days=7)
        query = query.filter(Post.created_at >= seven_days_ago)
    elif tab == 'following':
        if not current_user.is_authenticated: return redirect(url_for('auth.login'))
        followed_ids = [f.followed_id for f in Follow.query.filter_by(follower_id=current_user.id).all()]
        query = query.filter(Post.blog_front_id.in_(followed_ids)) if followed_ids else query.filter(Post.id == -1)

    posts = query.order_by(Post.is_pinned.desc(), Post.created_at.desc()).paginate(page=page, per_page=10, error_out=False)
    return render_template('blog/discover.html', posts=posts, current_tab=tab)

@blog_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_blog_front():
    if current_user.blog_front: return redirect(url_for('blog.view_blog', slug=current_user.blog_front.slug))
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
        new_blog = BlogFront(user_id=current_user.id, name=name, slug=slug, category=category, bio=bio)
        db.session.add(new_blog); db.session.commit()
        flash('🎉 Your Blog Front is live!', 'success')
        return redirect(url_for('blog.view_blog', slug=slug))
    return render_template('blog/create.html')

@blog_bp.route('/<slug>')
def view_blog(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    is_following = False
    if current_user.is_authenticated:
        is_following = Follow.query.filter_by(follower_id=current_user.id, followed_id=blog.id).first() is not None
    if current_user.is_authenticated and current_user.id == blog.user_id:
        posts = blog.posts.order_by(Post.is_pinned.desc(), Post.created_at.desc()).all()
    else:
        posts = blog.posts.filter_by(visibility='public').order_by(Post.is_pinned.desc(), Post.created_at.desc()).all()
    
    # 🎨 CUSTOM DESIGN RENDERER
    if blog.custom_html and blog.custom_html.strip():
        try:
            from flask import render_template_string
            rendered = render_template_string(blog.custom_html, blog=blog, posts=posts, current_user=current_user, is_following=is_following)
            return rendered
        except Exception as e:
            flash("Your custom design has an error. Showing default layout.", "warning")
            blog.custom_html = '' 
            db.session.commit()

    return render_template('blog/view.html', blog=blog, posts=posts, is_following=is_following)

@blog_bp.route('/<slug>/post/new', methods=['GET', 'POST'])
@login_required
def create_post(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    if current_user.id != blog.user_id: abort(403)

    if request.method == 'POST':
        post_type = request.form.get('post_type', 'short')
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        visibility = request.form.get('visibility', 'public')

        if post_type == 'article' and not title:
            flash('Articles must have a title.', 'danger')
            return render_template('blog/post_create.html', blog=blog, user_products=Product.query.join(Store).filter(Store.user_id == current_user.id).all())
        if not content:
            flash('Post content cannot be empty.', 'danger')
            return render_template('blog/post_create.html', blog=blog, user_products=Product.query.join(Store).filter(Store.user_id == current_user.id).all())

        promo_data = {}
        promo_type = request.form.get('promo_type', 'none')
        if promo_type == 'own':
            product_id = request.form.get('promo_product_id')
            if product_id:
                product = Product.query.join(Store).filter(Product.id == product_id, Store.user_id == current_user.id).first()
                if product:
                    promo_data = {'type': 'own', 'product_id': product.id, 'title': product.name, 'price': f"₦{product.current_price:,.0f}", 'image': product.image, 'store_slug': product.store.slug, 'url': f"/{product.store.slug}"}
        elif promo_type == 'external':
            promo_data = {'type': 'external', 'url': request.form.get('promo_url', '').strip(), 'title': request.form.get('promo_title', '').strip(), 'image': request.form.get('promo_image', '').strip(), 'price': request.form.get('promo_price', '').strip()}

        new_post = Post(
            blog_front_id=blog.id, post_type=post_type, title=title if title else None,
            content=content, visibility=visibility,
            promoted_products=json.dumps(promo_data) if promo_data else '[]'
        )
        db.session.add(new_post); db.session.commit()
        flash('✨ Post published successfully!', 'success')
        return redirect(url_for('blog.view_blog', slug=blog.slug))

    user_products = Product.query.join(Store).filter(Store.user_id == current_user.id).all()
    return render_template('blog/post_create.html', blog=blog, user_products=user_products)

@blog_bp.route('/<slug>/follow', methods=['POST'])
@login_required
def toggle_follow(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    if current_user.id == blog.user_id:
        flash("You can't follow your own blog!", 'warning'); return redirect(url_for('blog.view_blog', slug=slug))
    existing_follow = Follow.query.filter_by(follower_id=current_user.id, followed_id=blog.id).first()
    if existing_follow:
        db.session.delete(existing_follow); flash(f'Unfollowed {blog.name}', 'info')
    else:
        db.session.add(Follow(follower_id=current_user.id, followed_id=blog.id)); flash(f'Now following {blog.name}! 🎉', 'success')
    db.session.commit()
    return redirect(url_for('blog.view_blog', slug=slug))

@blog_bp.route('/post/<int:post_id>/report', methods=['POST'])
@login_required
def report_post(post_id):
    post = Post.query.get_or_404(post_id)
    reason = request.form.get('reason', '').strip()
    if not reason:
        flash('Please provide a reason.', 'warning'); return redirect(request.referrer or url_for('blog.discover'))
    if PostReport.query.filter_by(post_id=post_id, reporter_id=current_user.id).first():
        flash('You have already reported this post.', 'warning'); return redirect(request.referrer or url_for('blog.discover'))
    db.session.add(PostReport(post_id=post_id, reporter_id=current_user.id, reason=reason))
    db.session.commit()
    flash('Post reported. Admins will review it.', 'success')
    return redirect(request.referrer or url_for('blog.discover'))

@blog_bp.route('/post/<int:post_id>/delete', methods=['POST'])
@login_required
def delete_post(post_id):
    post = Post.query.get_or_404(post_id)
    if current_user.id != post.author_blog.user_id: abort(403)
    db.session.delete(post)
    db.session.commit()
    flash('Post deleted permanently.', 'success')
    return redirect(url_for('blog.view_blog', slug=post.author_blog.slug))

# -------------------------------------------------------------
# 🎨 EDIT BLOG DESIGN
# -------------------------------------------------------------
@blog_bp.route('/<slug>/design', methods=['GET', 'POST'])
@login_required
def edit_blog_design(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    if current_user.id != blog.user_id: abort(403)

    if request.method == 'POST':
        blog.custom_html = request.form.get('custom_html', '')
        db.session.commit()
        flash('✨ Blog design updated successfully!', 'success')
        return redirect(url_for('blog.view_blog', slug=slug))

    return render_template('blog/design.html', blog=blog)

# -------------------------------------------------------------
# ✨ ASYNC AI GENERATOR TRIGGER
# -------------------------------------------------------------
@blog_bp.route('/<slug>/generate-design', methods=['POST'])
@login_required
def generate_design(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    if current_user.id != blog.user_id: abort(403)

    prompt = request.form.get('prompt', '').strip()
    if not prompt:
        flash('Please enter a description.', 'warning')
        return redirect(url_for('blog.edit_blog_design', slug=slug))

    worker_url = os.environ.get('RENDER_WORKER_URL', 'https://marketplace-ai-worker-ko93.onrender.com/generate-blog-design')
    builder_secret = os.environ.get('BUILDER_SECRET_KEY', '')
    callback_url = "https://marketplace-beryl-delta.vercel.app/api/internal/blog-design-ready"

    blog.design_status = 'generating'
    blog.generated_html = '' # Clear old draft
    db.session.commit()

    try:
        requests.post(worker_url, json={
            "blog_id": blog.id,
            "prompt": prompt,
            "callback_url": callback_url,
            "secret": builder_secret
        }, timeout=2.0)
        flash('✨ AI is designing your blog! The page will update automatically...', 'info')
    except Exception as e:
        blog.design_status = 'idle'
        db.session.commit()
        flash(f'Failed to connect to AI worker: {e}', 'danger')

    return redirect(url_for('blog.edit_blog_design', slug=slug))

# -------------------------------------------------------------
# 📡 POLLING ENDPOINT FOR FRONTEND
# -------------------------------------------------------------
@blog_bp.route('/<slug>/design-status')
@login_required
def design_status(slug):
    blog = BlogFront.query.filter_by(slug=slug).first_or_404()
    if current_user.id != blog.user_id:
        return jsonify({"status": "error"}), 403
    return jsonify({"status": blog.design_status, "html": blog.generated_html})
