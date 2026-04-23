from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from db import get_db
from models import Game, GameCompletion, User
from schemas import (
    GameCompletionRead,
    GameCreate,
    GameRead,
    GameReadWithCompletion,
    GameUpdate,
    LeaderboardEntry,
)
from security import get_current_admin_user, get_current_user

router = APIRouter(prefix="/api/gamification", tags=["gamification"])


# Game to read with completion.
def _game_to_read_with_completion(
    game: Game,
    completed_ids: set[int],
) -> GameReadWithCompletion:
    data = GameRead.model_validate(game)
    return GameReadWithCompletion(
        **data.model_dump(),
        completed=game.id in completed_ids,
    )


# List games.
@router.get("/games", response_model=List[GameReadWithCompletion])
def list_games(
    include_inactive: bool = Query(False, description="Include inactive games (admin only)"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> List[GameReadWithCompletion]:
    """
    List games. By default returns only active games.
    Each game includes a 'completed' flag for the current user.
    If include_inactive=True, requires admin and returns all games (for management).
    """
    if include_inactive:
        if current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only admins can list inactive games",
            )
        games = db.query(Game).order_by(Game.created_at.desc()).all()
    else:
        games = db.query(Game).filter(Game.is_active.is_(True)).order_by(Game.created_at).all()

    completed_ids = {
        row[0]
        for row in db.query(GameCompletion.game_id)
        .filter(GameCompletion.user_id == current_user.id)
        .distinct()
        .all()
    }
    return [_game_to_read_with_completion(g, completed_ids) for g in games]


# Create game.
@router.post(
    "/games",
    response_model=GameRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin_user)],
)
def create_game(
    body: GameCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin_user),
) -> GameRead:
    """Create a new game/challenge. Admin only."""
    game = Game(
        title=body.title,
        description=body.description,
        points=body.points,
        is_active=True,
    )
    db.add(game)
    db.commit()
    db.refresh(game)
    return GameRead.model_validate(game)


# Update game.
@router.patch(
    "/games/{game_id}",
    response_model=GameRead,
    dependencies=[Depends(get_current_admin_user)],
)
def update_game(
    game_id: int,
    body: GameUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin_user),
) -> GameRead:
    """Update a game. Admin only."""
    game = db.query(Game).filter(Game.id == game_id).first()
    if not game:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")
    if body.title is not None:
        game.title = body.title.strip()
    if body.description is not None:
        game.description = body.description.strip() or None
    if body.points is not None:
        game.points = body.points
    if body.is_active is not None:
        game.is_active = body.is_active
    db.add(game)
    db.commit()
    db.refresh(game)
    return GameRead.model_validate(game)


# Delete game.
@router.delete(
    "/games/{game_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin_user)],
)
def delete_game(
    game_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin_user),
) -> None:
    """Delete a game and its completions. Admin only."""
    game = db.query(Game).filter(Game.id == game_id).first()
    if not game:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")
    db.delete(game)
    db.commit()


# Complete game.
@router.post(
    "/games/{game_id}/complete",
    response_model=GameCompletionRead,
    status_code=status.HTTP_201_CREATED,
)
def complete_game(
    game_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> GameCompletionRead:
    """
    Mark a game as completed for the current user.

    Only one completion record per user/game. If already completed, returns existing record.
    """
    game = db.query(Game).filter(Game.id == game_id, Game.is_active.is_(True)).first()
    if not game:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")

    existing = (
        db.query(GameCompletion)
        .filter(
            GameCompletion.user_id == current_user.id,
            GameCompletion.game_id == game_id,
        )
        .first()
    )
    if existing:
        return GameCompletionRead.model_validate(existing)

    completion = GameCompletion(user_id=current_user.id, game_id=game_id)
    db.add(completion)
    db.commit()
    db.refresh(completion)
    return GameCompletionRead.model_validate(completion)


# Leaderboard.
@router.get(
    "/leaderboard",
    response_model=List[LeaderboardEntry],
    dependencies=[Depends(get_current_admin_user)],
)
def leaderboard(db: Session = Depends(get_db)) -> List[LeaderboardEntry]:
    """
    Simple leaderboard based on sum of game.points for each user's completed games.
    """
    rows = (
        db.query(
            User.id.label("user_id"),
            User.email,
            User.full_name,
            func.coalesce(func.sum(Game.points), 0).label("total_points"),
        )
        .join(GameCompletion, GameCompletion.user_id == User.id)
        .join(Game, Game.id == GameCompletion.game_id)
        .group_by(User.id, User.email, User.full_name)
        .order_by(func.sum(Game.points).desc())
        .all()
    )

    return [
        LeaderboardEntry(
            user_id=row.user_id,
            email=row.email,
            full_name=row.full_name,
            total_points=row.total_points,
        )
        for row in rows
    ]

