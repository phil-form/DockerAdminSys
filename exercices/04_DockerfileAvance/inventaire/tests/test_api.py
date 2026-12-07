def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_seed(client):
    names = [i["name"] for i in client.get("/items").json()]
    assert names == ["Clavier", "Souris", "Écran 27 pouces"]


def test_create_and_get(client):
    r = client.post("/items", json={"name": "Webcam", "quantity": 7})
    assert r.status_code == 201
    item_id = r.json()["id"]
    assert client.get(f"/items/{item_id}").json()["quantity"] == 7


def test_duplicate_is_rejected(client):
    assert client.post("/items", json={"name": "Clavier"}).status_code == 409


def test_negative_quantity_is_rejected(client):
    assert client.post("/items", json={"name": "Câble", "quantity": -1}).status_code == 422


def test_update_quantity(client):
    r = client.patch("/items/2", json={"quantity": 0})
    assert r.status_code == 200 and r.json()["quantity"] == 0


def test_delete(client):
    assert client.delete("/items/1").status_code == 204
    assert client.get("/items/1").status_code == 404
