# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.


from typing import Any

from flask import current_app
from flask_appbuilder.security.sqla.models import User
from pytest_mock import MockerFixture
from sqlalchemy import event
from sqlalchemy.orm.session import Session

from superset import db
from superset.tasks.types import FixedExecutor


def _count_chart_list_queries(client: Any, session: Session, expected_rows: int) -> int:
    """
    Request the chart list and return how many SQL statements it ran, leaving out
    the row level security lookups, which run once per dataset.
    """
    statements: list[str] = []

    def record(*args: Any) -> None:
        """
        Keep the statement text of each executed cursor.
        """
        if "rls_filter_tables" not in args[2]:
            statements.append(args[2])

    engine = session.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    try:
        response = client.get("/api/v1/chart/?q=(page_size:100)")
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert response.status_code == 200
    assert response.json["count"] == expected_rows
    return len(statements)


def test_chart_list_query_count_does_not_grow_with_rows(
    session: Session,
    client: Any,
    full_api_access: None,
    mocker: MockerFixture,
) -> None:
    """
    Test that the chart list does not run extra queries for each listed chart.
    """
    from superset.charts.api import ChartRestApi
    from superset.connectors.sqla.models import SqlaTable
    from superset.models.core import Database
    from superset.models.slice import Slice

    mocker.patch.object(ChartRestApi.datamodel, "_session", session)
    Slice.metadata.create_all(session.get_bind())  # pylint: disable=no-member

    mocker.patch.dict(
        current_app.config, {"THUMBNAIL_EXECUTORS": [FixedExecutor("admin")]}
    )
    database = Database(database_name="my_db", sqlalchemy_uri="sqlite://")
    db.session.add_all(
        [
            database,
            User(
                first_name="admin",
                last_name="admin",
                username="admin",
                email="admin@example.org",
            ),
        ]
    )
    db.session.commit()

    def add_charts(count: int) -> None:
        """
        Add charts, each on its own dataset, and expire the session so nothing is
        preloaded.
        """
        for index in range(count):
            table = SqlaTable(
                table_name=f"table {index}", schema="my_schema", database=database
            )
            db.session.add(table)
            db.session.flush()
            db.session.add(
                Slice(
                    slice_name=f"chart {index}",
                    datasource_id=table.id,
                    datasource_type="table",
                    viz_type="table",
                    params="{}",
                )
            )
        db.session.commit()
        db.session.expire_all()

    add_charts(2)
    queries_for_two = _count_chart_list_queries(client, session, 2)
    add_charts(6)
    queries_for_eight = _count_chart_list_queries(client, session, 8)

    assert queries_for_eight == queries_for_two
