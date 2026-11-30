-- Author: Janvi Chitroda
-- Copyright (c) 2026 Janvi Chitroda. All rights reserved.
-- Project: Investment Data Recon — Portfolio
-- Unauthorized copying or redistribution of this content is prohibited.

{# True when two numbers differ by more than tol. One-sided nulls count as a difference; two nulls don't. #}
{% macro diff_exceeds(a, b, tol) -%}
    (case
        when {{ a }} is null and {{ b }} is null then false
        when {{ a }} is null or  {{ b }} is null then true
        else abs({{ a }} - {{ b }}) > {{ tol }}
     end)
{%- endmacro %}
