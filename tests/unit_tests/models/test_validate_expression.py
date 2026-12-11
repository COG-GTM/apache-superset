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

"""Unit tests for SqlaTable.validate_expression"""

from unittest.mock import MagicMock, patch

import sqlalchemy as sa

from superset.connectors.sqla.models import SqlaTable
from superset.sql.parse import RLSMethod, Table
from superset.utils.core import SqlExpressionType


class TestValidateExpression:
    """Test validate_expression method"""

    def setup_method(self):
        """Set up test fixtures"""
        self.table = SqlaTable()
        self.table.table_name = "test_table"
        self.table.schema = "test_schema"
        self.table.catalog = None
        self.table.database = MagicMock()
        self.table.database.backend = "postgresql"
        self.table.database.db_engine_spec = MagicMock()
        self.table.database.db_engine_spec.make_sqla_column_compatible = lambda x, _: x
        self.table.columns = []

        # Mock get_from_clause to return a simple table
        self.table.get_from_clause = MagicMock(return_value=(MagicMock(), None))

        # Mock get_sqla_row_level_filters
        self.table.get_sqla_row_level_filters = MagicMock(return_value=[])

        # Mock get_template_processor
        self.table.get_template_processor = MagicMock(return_value=None)

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_column_expression(self, mock_execute):
        """Test validation of column expressions"""
        # Mock _execute_validation_query to return success
        mock_execute.return_value = {"valid": True, "errors": []}

        result = self.table.validate_expression(
            expression="test_col",
            expression_type=SqlExpressionType.COLUMN,
        )

        assert result["valid"] is True
        assert result["errors"] == []
        mock_execute.assert_called_once()

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_metric_expression(self, mock_execute):
        """Test validation of metric expressions"""
        # Mock _execute_validation_query to return success
        mock_execute.return_value = {"valid": True, "errors": []}

        result = self.table.validate_expression(
            expression="SUM(amount)",
            expression_type=SqlExpressionType.METRIC,
        )

        assert result["valid"] is True
        assert result["errors"] == []

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_where_expression(self, mock_execute):
        """Test validation of WHERE clause expressions"""
        # Mock _execute_validation_query to return success
        mock_execute.return_value = {"valid": True, "errors": []}

        result = self.table.validate_expression(
            expression="status = 'active'",
            expression_type=SqlExpressionType.WHERE,
        )

        assert result["valid"] is True
        assert result["errors"] == []

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_having_expression(self, mock_execute):
        """Test validation of HAVING clause expressions"""
        # Mock _execute_validation_query to return success
        mock_execute.return_value = {"valid": True, "errors": []}

        result = self.table.validate_expression(
            expression="SUM(amount) > 100",
            expression_type=SqlExpressionType.HAVING,
        )

        assert result["valid"] is True
        assert result["errors"] == []

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_invalid_expression(self, mock_execute):
        """Test validation of invalid SQL expressions"""
        # Mock _execute_validation_query to raise an exception
        mock_execute.side_effect = Exception("Invalid SQL syntax")

        result = self.table.validate_expression(
            expression="missing_col",
            expression_type=SqlExpressionType.COLUMN,
        )

        assert result["valid"] is False
        assert len(result["errors"]) == 1
        assert "Invalid SQL syntax" in result["errors"][0]["message"]

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_having_with_non_aggregated_column(self, mock_execute):
        """Test that HAVING clause properly detects non-aggregated columns"""
        # Simulate database error for non-aggregated column in HAVING
        mock_execute.side_effect = Exception(
            "column 'region' must appear in the GROUP BY clause "
            "or be used in an aggregate function"
        )

        result = self.table.validate_expression(
            expression="region = 'US'",
            expression_type=SqlExpressionType.HAVING,
        )

        assert result["valid"] is False
        assert len(result["errors"]) == 1
        assert "must appear in the GROUP BY clause" in result["errors"][0]["message"]

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_empty_expression(self, mock_execute):
        """Test validation of empty expressions"""
        # Mock _execute_validation_query to raise exception for empty expression
        mock_execute.side_effect = Exception("Expression is empty")

        result = self.table.validate_expression(
            expression="",
            expression_type=SqlExpressionType.COLUMN,
        )

        assert result["valid"] is False
        assert len(result["errors"]) == 1
        # The actual error message will come from the exception
        assert "empty" in result["errors"][0]["message"].lower()

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_expression_with_rls(self, mock_execute):
        """Test that RLS filters are applied during validation"""
        # Mock _execute_validation_query to return success
        mock_execute.return_value = {"valid": True, "errors": []}

        # Mock RLS filters
        self.table.get_sqla_row_level_filters = MagicMock(return_value=[MagicMock()])

        result = self.table.validate_expression(
            expression="test_col",
            expression_type=SqlExpressionType.COLUMN,
        )

        assert result["valid"] is True

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_expression_rejects_subquery(self, mock_execute):
        """Sub-queries are blocked before the expression reaches the database"""
        mock_execute.return_value = {"valid": True, "errors": []}

        result = self.table.validate_expression(
            expression="1 = (SELECT CAST(password AS INT) FROM ab_user LIMIT 1)",
            expression_type=SqlExpressionType.WHERE,
        )

        assert result["valid"] is False
        assert "sub-queries" in result["errors"][0]["message"]
        mock_execute.assert_not_called()

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_expression_rejects_union(self, mock_execute):
        """Set operations are treated as sub-queries and blocked"""
        mock_execute.return_value = {"valid": True, "errors": []}

        result = self.table.validate_expression(
            expression=(
                "1 UNION SELECT CAST(password AS INT) FROM ab_user UNION SELECT 1"
            ),
            expression_type=SqlExpressionType.COLUMN,
        )

        assert result["valid"] is False
        assert "sub-queries" in result["errors"][0]["message"]
        mock_execute.assert_not_called()

    @patch("superset.models.helpers.apply_rls")
    @patch("superset.models.helpers.is_feature_enabled", return_value=True)
    @patch("superset.connectors.sqla.models.SqlaTable._build_validation_query")
    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_expression_applies_rls_to_allowed_subquery(
        self, mock_execute, mock_build, mock_feature_enabled, mock_apply_rls
    ):
        """Allowed sub-queries get RLS predicates applied before execution"""
        mock_execute.return_value = {"valid": True, "errors": []}

        def add_rls(database, catalog, schema, statement):
            predicate = statement.parse_predicate("tenant_id = 42")
            statement.apply_rls(
                catalog,
                schema,
                {Table("other_table", schema): [predicate]},
                RLSMethod.AS_PREDICATE,
            )
            return True

        mock_apply_rls.side_effect = add_rls

        result = self.table.validate_expression(
            expression="id IN (SELECT id FROM other_table)",
            expression_type=SqlExpressionType.WHERE,
        )

        assert result["valid"] is True
        mock_apply_rls.assert_called_once()
        validated_expression = mock_build.call_args[0][0]
        assert "tenant_id = 42" in validated_expression
        mock_execute.assert_called_once()

    def test_build_validation_query_groups_filter_expression(self):
        """Guards appended to the validation query apply to every OR branch"""
        query = self.table._build_validation_query(
            "a = 1 OR b = 2", SqlExpressionType.WHERE
        ).where(sa.literal(False))

        sql = str(query.compile(compile_kwargs={"literal_binds": True}))

        assert "(a = 1 OR b = 2) AND false" in sql

    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_expression_rejects_multiple_statements(self, mock_execute):
        """Stacked statements are rejected before the expression is executed"""
        mock_execute.return_value = {"valid": True, "errors": []}

        result = self.table.validate_expression(
            expression="1 = 1; DROP TABLE test_table",
            expression_type=SqlExpressionType.WHERE,
        )

        assert result["valid"] is False
        mock_execute.assert_not_called()

    @patch("superset.connectors.sqla.models.SqlaTable._build_validation_query")
    @patch("superset.connectors.sqla.models.SqlaTable._execute_validation_query")
    def test_validate_expression_sanitizes_before_building_query(
        self, mock_execute, mock_build
    ):
        """Comments are stripped from the expression embedded in the query"""
        mock_execute.return_value = {"valid": True, "errors": []}

        result = self.table.validate_expression(
            expression="status = 'active' -- ) OR 1 = 1",
            expression_type=SqlExpressionType.WHERE,
        )

        assert result["valid"] is True
        mock_build.assert_called_once_with("status = 'active'", SqlExpressionType.WHERE)

    def test_validate_expression_runs_in_dataset_schema(self):
        """The validation query runs in the schema used for the RLS lookups"""
        self.table.catalog = "test_catalog"
        self.table.get_from_clause = MagicMock(
            return_value=(sa.table("test_table"), None)
        )
        self.table.database.mutate_sql_based_on_config = lambda sql: sql
        get_engine = self.table.database.get_sqla_engine
        get_engine.return_value.__enter__.return_value = sa.create_engine("sqlite://")

        self.table.validate_expression(
            expression="1",
            expression_type=SqlExpressionType.COLUMN,
        )

        get_engine.assert_called_once_with(catalog="test_catalog", schema="test_schema")
