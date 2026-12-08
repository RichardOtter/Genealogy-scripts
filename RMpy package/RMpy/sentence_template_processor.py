"""
Sentence Template Language Processor

A template language for genealogy citations that supports:
- Field substitution with capitalization options
- Formatting codes (HTML-like markup)
- Simple and value switches with conditional logic
- Nested switches
- Escape characters for literal output
"""

import re
from typing import Dict, Tuple, Optional


class TemplateProcessingError(Exception):
    """Raised when template processing fails."""
    pass


class TemplateProcessor:
    """
    Processes genealogy citation templates.
    """
    
    def __init__(self, template: Optional[str], field_data: Dict[str, Tuple[str, str]], 
                 flags: Optional[Dict[str, str]] = None):
        """
        Initialize the template processor.
        
        Args:
            template: The template string (None or empty uses default template)
            field_data: Dict mapping field names to (data_type, value) tuples
            flags: Dict mapping flag names to values (None treated as empty)
            
        Raises:
            TemplateProcessingError: If field_data is empty (must contain schema fields)
        """
        if not field_data:
            raise TemplateProcessingError(
                "field_data cannot be empty. It must contain all fields from the template schema, "
                "even if some values are None (missing from citation)."
            )
        
        self.template = template if template else None
        self.field_data = field_data
        self.flags = flags or {}
        
        # Normalize field names to lowercase for case-insensitive lookup
        self.field_data_normalized = {
            name.casefold(): (dtype, value) 
            for name, (dtype, value) in self.field_data.items()
        }
    
    def process(self) -> str:
        """
        Process the template and return the result.
        """
        if not self.template:
            return self._get_default_template()
        
        result = self._process_template(self.template)
        return result
    
    def _get_default_template(self) -> str:
        """Generate the default template from field data."""
        values = []
        for name, (dtype, value) in self.field_data.items():
            if value:
                # Non-empty value: use it
                values.append(value)
            elif value is None:
                # None value: use placeholder [FieldName]
                values.append(f"[{name}]")
            else:
                # Empty string: use empty string (preserves separator)
                values.append("")
        return "; ".join(values) if self.field_data else ""
    
    def _process_template(self, text: str) -> str:
        """Process the template string."""
        # First, protect formatting tags and escape sequences
        text = self._protect_formatting_tags(text)
        text = self._protect_escapes(text)
        
        # Process switches recursively (innermost first)
        text = self._process_switches(text)
        
        # Process fields
        text = self._process_fields(text)
        
        # Clean up empty formatting tags
        text = self._clean_empty_format_tags(text)
        
        # Restore escaped characters and formatting tags
        text = self._unprotect_escapes(text)
        text = self._unprotect_formatting_tags(text)
        
        return text
    
    def _protect_escapes(self, text: str) -> str:
        """Replace escape sequences with safe placeholders."""
        replacements = [
            ('/[', '\x00ESC_LBRACKET\x00'),
            ('/]', '\x00ESC_RBRACKET\x00'),
            ('/<', '\x00ESC_LANGLE\x00'),
            ('/>', '\x00ESC_RANGLE\x00'),
            ('//', '\x00ESC_SLASH\x00'),
        ]
        for escaped, placeholder in replacements:
            text = text.replace(escaped, placeholder)
        return text
    
    def _protect_formatting_tags(self, text: str) -> str:
        """Protect formatting tags from being interpreted as switches."""
        # Supported tags: i, b, u, sc, sup, sub
        tags = ['i', 'b', 'u', 'sc', 'sup', 'sub']
        for tag in tags:
            # Protect opening tag
            text = text.replace(f'<{tag}>', f'\x00FMT_OPEN_{tag.upper()}\x00')
            text = text.replace(f'<{tag.upper()}>', f'\x00FMT_OPEN_{tag.upper()}\x00')
            # Protect closing tag
            text = text.replace(f'</{tag}>', f'\x00FMT_CLOSE_{tag.upper()}\x00')
            text = text.replace(f'</{tag.upper()}>', f'\x00FMT_CLOSE_{tag.upper()}\x00')
        return text
    
    def _unprotect_formatting_tags(self, text: str) -> str:
        """Restore formatting tags from placeholders."""
        tags = ['I', 'B', 'U', 'SC', 'SUP', 'SUB']
        for tag in tags:
            text = text.replace(f'\x00FMT_OPEN_{tag}\x00', f'<{tag.lower()}>')
            text = text.replace(f'\x00FMT_CLOSE_{tag}\x00', f'</{tag.lower()}>')
        return text
    
    def _unprotect_escapes(self, text: str) -> str:
        """Restore escaped characters from placeholders."""
        replacements = [
            ('\x00ESC_LBRACKET\x00', '['),
            ('\x00ESC_RBRACKET\x00', ']'),
            ('\x00ESC_LANGLE\x00', '<'),
            ('\x00ESC_RANGLE\x00', '>'),
            ('\x00ESC_SLASH\x00', '/'),
        ]
        for placeholder, char in replacements:
            text = text.replace(placeholder, char)
        return text
    
    def _process_switches(self, text: str) -> str:
        """Process switches recursively, handling innermost first."""
        while '<' in text:
            # Find an innermost switch (one with no < or > immediately inside at depth 1)
            innermost_switch = self._find_innermost_switch(text)
            if not innermost_switch:
                break
            
            start, end, switch_text = innermost_switch
            if switch_text.startswith('<?'):
                result = self._process_value_switch(switch_text)
            else:
                result = self._process_simple_switch(switch_text)
            
            # Replace in text and continue
            text = text[:start] + result + text[end+1:]
        
        return text
    
    def _find_innermost_switch(self, text: str) -> Optional[Tuple[int, int, str]]:
        """
        Find an innermost switch (no unescaped < or > inside).
        
        Returns (start_pos, end_pos, switch_text) or None.
        """
        pos = 0
        while pos < len(text):
            if text[pos] == '<':
                # Check if this starts a switch
                end = self._find_matching_angle(text, pos)
                if end != -1:
                    switch_text = text[pos:end+1]
                    # Check if it's innermost (no < or > inside at depth 1)
                    inner = switch_text[1:-1]
                    # Count < and > at depth 0 in the inner content
                    has_inner_switches = False
                    depth = 0
                    for char in inner:
                        if char == '<':
                            depth += 1
                            if depth == 1:
                                has_inner_switches = True
                                break
                        elif char == '>':
                            depth -= 1
                    
                    if not has_inner_switches:
                        # This is an innermost switch
                        return (pos, end, switch_text)
            
            pos += 1
        
        return None
    
    def _find_matching_angle(self, text: str, start: int) -> int:
        """Find matching > for < at position start."""
        if start >= len(text) or text[start] != '<':
            return -1
        
        depth = 1
        pos = start + 1
        
        while pos < len(text):
            if text[pos] == '<':
                depth += 1
            elif text[pos] == '>':
                depth -= 1
                if depth == 0:
                    return pos
            pos += 1
        
        return -1
    
    def _process_simple_switch(self, switch_text: str) -> str:
        """Process simple switch: <piece1|piece2|piece3>"""
        inner = switch_text[1:-1]  # Remove < and >
        pieces = self._split_switch_pieces(inner)
        
        for piece in pieces:
            # Check if this piece should be used
            if self._piece_is_valid(piece):
                return piece
        
        return ""
    
    def _process_value_switch(self, switch_text: str) -> str:
        """Process value switch: <?[Expression]|True|False>"""
        if not switch_text.startswith('<?') or not switch_text.endswith('>'):
            return switch_text
        
        inner = switch_text[2:-1]  # Remove <? and >
        pieces = self._split_switch_pieces(inner)
        
        if len(pieces) < 2:
            return ""
        
        expression = pieces[0].strip()
        has_value = self._evaluate_expression(expression)
        
        if has_value:
            return pieces[1].strip() if len(pieces) > 1 else ""
        else:
            return pieces[2].strip() if len(pieces) > 2 else ""
    
    def _split_switch_pieces(self, text: str) -> list:
        """Split switch by | but respect nesting."""
        pieces = []
        current = []
        depth = 0
        
        for char in text:
            if char == '<':
                depth += 1
                current.append(char)
            elif char == '>':
                depth -= 1
                current.append(char)
            elif char == '|' and depth == 0:
                pieces.append(''.join(current))
                current = []
            else:
                current.append(char)
        
        if current or not pieces:  # Include last piece even if empty
            pieces.append(''.join(current))
        
        return pieces
    
    def _piece_is_valid(self, piece: str) -> bool:
        """Check if a piece should be used (all fields have values or no fields).
        
        For simple switches, a field must have a non-empty, non-None value.
        """
        # Find all field references [fieldname:options]
        field_pattern = r'\[([^\[\]]+)\]'
        fields = re.findall(field_pattern, piece)
        
        if not fields:
            # No fields means this piece is complete
            return True
        
        # Check if all fields have non-empty, non-None values
        for field_text in fields:
            field_name = field_text.split(':')[0].strip()
            if not self._has_field_value_for_simple_switch(field_name):
                return False
        
        return True
    
    def _evaluate_expression(self, expr: str) -> bool:
        """Evaluate if a field expression has a value."""
        field_match = re.match(r'\[([^\[\]]+)\]', expr)
        if not field_match:
            return False
        
        field_text = field_match.group(1)
        field_name = field_text.split(':')[0].strip()
        return self._has_field_value(field_name)
    
    def _has_field_value_for_simple_switch(self, field_name: str) -> bool:
        """Check if a field has a usable value in a simple switch context.
        
        For simple switches:
        - Non-empty strings: has value
        - None: HAS value (produces visible [fieldname] placeholder, an error marker)
        - Empty strings: NO value (produces no visible output)
        
        This is used to determine if a switch piece is valid. None values are treated
        as producing output (the placeholder) which signals missing citation data to the user.
        """
        field_key = field_name.casefold()
        if field_key not in self.field_data_normalized:
            return False
        _, value = self.field_data_normalized[field_key]
        # None produces [fieldname] placeholder (non-empty error marker)
        # Empty string produces nothing
        # Non-empty strings produce their value
        return value is None or bool(value)
    
    def _has_field_value(self, field_name: str) -> bool:
        """Check if a field exists and has a non-empty value.
        
        For value switches:
        - None is treated as HAS value (field exists but missing from citation)
        - Empty string is treated as NO value (field is blank in citation)
        - Non-empty strings are treated as HAS value
        """
        field_key = field_name.casefold()
        if field_key not in self.field_data_normalized:
            return False
        _, value = self.field_data_normalized[field_key]
        # None is considered as "having a value" (field exists, just missing from data)
        # Empty string is considered as "not having a value" (field is blank)
        if value is None:
            return True
        return bool(value)
    
    def _get_field_value(self, field_name: str) -> tuple:
        """Get the value and type of a field.
        
        Returns:
            (value, is_none) where:
            - value: the actual value or empty string
            - is_none: True if original value was None
        """
        field_key = field_name.casefold()
        if field_key in self.field_data_normalized:
            _, value = self.field_data_normalized[field_key]
            if value is None:
                return ("", True)
            return (value or "", False)
        return ("", False)
    
    def _process_fields(self, text: str) -> str:
        """Replace field references with values."""
        def replace_field(match):
            field_spec = match.group(1)
            field_name = field_spec.split(':')[0].strip()
            
            # Check if field exists in data
            if not self._field_exists(field_name):
                # Missing field - output [FieldName]
                return f"[{field_spec}]"
            
            # Field exists, process it (may be empty)
            result = self._substitute_field(field_spec)
            return result
        
        return re.sub(r'\[([^\[\]]+)\]', replace_field, text)
    
    def _field_exists(self, field_name: str) -> bool:
        """Check if a field exists in the data (regardless of value)."""
        field_key = field_name.casefold()
        return field_key in self.field_data_normalized
    
    def _substitute_field(self, field_spec: str) -> str:
        """Substitute a field specification.
        
        Returns:
        - [FieldName] if value is None (missing data)
        - Empty string if value is empty string
        - Processed value otherwise
        """
        parts = [p.strip() for p in field_spec.split(':')]
        field_name = parts[0]
        options = parts[1:]
        
        value, is_none = self._get_field_value(field_name)
        
        # If field value is None, return placeholder
        if is_none:
            return f"[{field_name}]"
        
        # If field value is empty string, return empty string (not None)
        if not value:
            return ""
        
        # Apply options
        for option in options:
            option_lower = option.casefold()
            if option_lower == "nocaps":
                pass  # Default
            elif option_lower == "upper":
                value = value.upper()
            elif option_lower == "lower":
                value = value.lower()
            elif option_lower == "caps":
                # Capitalize first letter only
                value = value[0].upper() + value[1:] if value else ""
            elif option_lower == "proper":
                # Proper case
                value = self._proper_case(value)
        
        return value
    
    def _proper_case(self, text: str) -> str:
        """Convert to proper case (capitalize first letter of each word)."""
        if not text:
            return text
        
        result = []
        words = text.split(' ')
        for word in words:
            if word:
                result.append(word[0].upper() + word[1:].lower())
            else:
                result.append(word)
        
        return ' '.join(result)
    
    def _clean_empty_format_tags(self, text: str) -> str:
        """Remove empty formatting tags (before unprotecting)."""
        # Match placeholders for tags with only whitespace between them
        for tag in ['I', 'B', 'U', 'SC', 'SUP', 'SUB']:
            # Match opening tag followed by closing tag with only whitespace
            pattern = f'\x00FMT_OPEN_{tag}\x00\\s*\x00FMT_CLOSE_{tag}\x00'
            text = re.sub(pattern, '', text)
        
        return text


def process_template(template: Optional[str], 
                    field_data: Dict[str, Tuple[str, str]], 
                    flags: Optional[Dict[str, str]] = None) -> str:
    """
    Process a genealogy citation template.
    
    Args:
        template: The template string (None or empty uses default)
        field_data: Dictionary mapping field names to (data_type, value) tuples
                   Data types: "Name", "Date", "Place", "Text"
        flags: Optional dictionary of flags (None treated as empty)
    
    Returns:
        Processed template string
    """
    try:
        processor = TemplateProcessor(template, field_data, flags)
        return processor.process()
    except Exception as exc:
        raise TemplateProcessingError(f"Template processing error: {exc}") from exc
